"""hf_runtime.py - runs Gemma 3 1B with Hugging Face Transformers, with and without the trained LoRA adapter.

The Ollama copy of Gemma is a quantized GGUF file that cannot carry the PEFT adapter, so the fine-tuned model runs
here. "Before PEFT" and "after PEFT" use the same weights, prompt and settings; only the adapter is switched.
"""
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent
FILES = ["*.json", "*.safetensors", "*.model", "*.jinja", "*.md"]  # what the README download command fetches
# Public copy of google/gemma-3-1b-it (the Google repository needs a signed-in account). Gemma terms of use apply.
BASE_MODEL = "unsloth/gemma-3-1b-it"
ADAPTER_DIR = ROOT / "finetune" / "adapter"
BASE_NAME = "Gemma 3 1B HF (before PEFT)"
PEFT_NAME = "Gemma 3 1B HF + LoRA (after PEFT)"
NAMES = (BASE_NAME, PEFT_NAME)
MAX_NEW_TOKENS = 200

lock = threading.Lock()
_loaded = None  # (tokenizer, model)


def weights_path():
    """Local folder of the downloaded base model, or None. Never downloads."""
    try:
        from huggingface_hub import snapshot_download
        path = Path(snapshot_download(BASE_MODEL, local_files_only=True, allow_patterns=FILES))
    except Exception:
        return None
    return path if list(path.glob("*.safetensors")) else None


def available(name):
    if weights_path() is None:
        return False
    return name == BASE_NAME or (ADAPTER_DIR / "adapter_model.safetensors").exists()


def compute_in_float32(model):
    """Weights stay in bfloat16 (half the memory); every matrix multiplication runs in float32.

    On CPUs without native bfloat16 support (such as 12th-gen Intel laptops) this is about ten times faster.
    """
    import torch

    def forward(layer):
        return lambda x: torch.nn.functional.linear(
            x.float(), layer.weight.float(), None if layer.bias is None else layer.bias.float())

    for module in model.modules():
        if isinstance(module, torch.nn.Linear) and module.weight.dtype == torch.bfloat16:
            module.forward = forward(module)
    return model


def load():
    """Load the tokenizer and the model with the adapter attached (once)."""
    global _loaded
    if _loaded is None:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        path = weights_path()
        if path is None:
            raise LookupError(f"Base model {BASE_MODEL} is not downloaded. See README > PEFT.")
        tokenizer = AutoTokenizer.from_pretrained(path)
        model = compute_in_float32(AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16,
                                                                        low_cpu_mem_usage=True))
        if (ADAPTER_DIR / "adapter_model.safetensors").exists():
            model = PeftModel.from_pretrained(model, ADAPTER_DIR)
        model.eval()
        _loaded = (tokenizer, model)
    return _loaded


def unload():
    """Free the memory (used before Ollama has to load a model on this machine)."""
    global _loaded
    if lock.acquire(blocking=False):  # never pull the model away from a running generation
        try:
            _loaded = None
            import gc
            gc.collect()
        finally:
            lock.release()


def encode(tokenizer, messages, add_generation_prompt):
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=add_generation_prompt)
    return tokenizer(text, return_tensors="pt", add_special_tokens=False)["input_ids"]


def generate(name, messages):
    """Return (answer text, seconds). Greedy decoding, so a repeated question gives a repeated answer."""
    import contextlib

    import torch

    with lock:
        tokenizer, model = load()
        adapted = hasattr(model, "disable_adapter")
        if name == PEFT_NAME and not adapted:
            raise LookupError("No trained adapter found in finetune/adapter. Run finetune/train_lora.py first.")
        started = time.perf_counter()
        ids = encode(tokenizer, messages, True)
        switch = model.disable_adapter() if name == BASE_NAME and adapted else contextlib.nullcontext()
        with switch, torch.inference_mode():
            output = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), max_new_tokens=MAX_NEW_TOKENS,
                                    do_sample=False, pad_token_id=tokenizer.pad_token_id,
                                    eos_token_id=[tokenizer.eos_token_id, tokenizer.convert_tokens_to_ids("<end_of_turn>")])
        answer = tokenizer.decode(output[0, ids.shape[1]:], skip_special_tokens=True).strip()
        return answer, time.perf_counter() - started
