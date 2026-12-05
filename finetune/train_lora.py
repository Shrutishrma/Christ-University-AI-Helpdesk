"""train_lora.py - LoRA fine-tuning of Gemma 3 1B on this machine (CPU).

Only the small LoRA matrices are trained; the base weights stay frozen. The adapter, the measured losses and the
exact configuration are written to finetune/adapter and finetune/results.
Run:  .\\.venv\\Scripts\\python.exe finetune\\train_lora.py            (add --max-steps 3 for a quick check)
"""
import argparse
import json
import platform
import random
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
import torch  # noqa: E402
from peft import LoraConfig, get_peft_model  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

import hf_runtime  # noqa: E402
import llm  # noqa: E402

HERE = Path(__file__).parent
RESULTS = HERE / "results"
CONFIG = {"lora_r": 8, "lora_alpha": 16, "lora_dropout": 0.05, "learning_rate": 2e-4, "epochs": 3,
          "batch_size": 1, "gradient_accumulation": 4, "max_length": 1024, "weight_decay": 0.01, "seed": 42,
          "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]}


def read(name):
    return [json.loads(line) for line in (HERE / "data" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]


def tokenize(tokenizer, example):
    """Same prompt as the live RAG pipeline; the loss is computed on the answer tokens only."""
    messages = llm.build_messages(example["question"], example["chunks"])
    prompt = hf_runtime.encode(tokenizer, messages, True)[0]
    full = hf_runtime.encode(tokenizer, messages + [{"role": "assistant", "content": example["answer"]}], False)[0]
    assert torch.equal(full[:len(prompt)], prompt), "prompt is not a prefix of the training text"
    labels = full.clone()
    labels[:len(prompt)] = -100
    return full, labels


def loss_of(model, item):
    """Cross-entropy on the answer tokens. Logits are computed for the answer positions only (saves memory)."""
    ids, labels = item
    keep = int((labels != -100).sum()) + 1  # the answer sits at the end; one extra position predicts its first token
    logits = model(input_ids=ids[None], use_cache=False, logits_to_keep=keep).logits[0]
    return torch.nn.functional.cross_entropy(logits[:-1].float(), labels[-(keep - 1):])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-steps", type=int, help="stop early (smoke test; nothing is saved)")
    args = parser.parse_args()
    torch.manual_seed(CONFIG["seed"])
    random.seed(CONFIG["seed"])

    path = hf_runtime.weights_path()
    assert path, "download the base model first (see README > PEFT)"
    tokenizer = AutoTokenizer.from_pretrained(path)
    model = hf_runtime.compute_in_float32(
        AutoModelForCausalLM.from_pretrained(path, dtype=torch.bfloat16, low_cpu_mem_usage=True))
    model = get_peft_model(model, LoraConfig(
        task_type="CAUSAL_LM", r=CONFIG["lora_r"], lora_alpha=CONFIG["lora_alpha"],
        lora_dropout=CONFIG["lora_dropout"], target_modules=CONFIG["target_modules"]))
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    trainable, total = model.get_nb_trainable_parameters()
    print(f"trainable {trainable:,} of {total:,} parameters ({100 * trainable / total:.3f}%)", flush=True)

    train = [tokenize(tokenizer, e) for e in read("train")]
    validation = [tokenize(tokenizer, e) for e in read("validation")]
    train = [t for t in train if len(t[0]) <= CONFIG["max_length"]]
    validation = [t for t in validation if len(t[0]) <= CONFIG["max_length"]]

    def validate():
        model.eval()
        with torch.no_grad():
            value = sum(loss_of(model, item).item() for item in validation) / len(validation)
        model.train()
        return value

    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],
                                  lr=CONFIG["learning_rate"], weight_decay=CONFIG["weight_decay"])
    accumulate = CONFIG["gradient_accumulation"]
    process, peak, started = psutil.Process(), 0, time.time()
    history = {"steps": [], "validation": [{"epoch": 0, "loss": round(validate(), 4)}]}
    print("validation loss before training:", history["validation"][0]["loss"], flush=True)
    step = 0
    for epoch in range(1, CONFIG["epochs"] + 1):
        order = random.sample(range(len(train)), len(train))
        for start in range(0, len(order), accumulate):
            group = order[start:start + accumulate]
            optimizer.zero_grad()
            total_loss = 0.0
            for index in group:
                loss = loss_of(model, train[index])
                (loss / len(group)).backward()
                total_loss += loss.item() / len(group)
                peak = max(peak, process.memory_info().rss)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            step += 1
            history["steps"].append({"step": step, "epoch": epoch, "loss": round(total_loss, 4),
                                     "seconds": round(time.time() - started, 1)})
            print(f"epoch {epoch} step {step} loss {total_loss:.4f} elapsed {time.time() - started:.0f}s", flush=True)
            if args.max_steps and step >= args.max_steps:
                print("smoke test finished; nothing saved")
                return
        history["validation"].append({"epoch": epoch, "loss": round(validate(), 4)})
        print("validation loss after epoch", epoch, history["validation"][-1]["loss"], flush=True)
        model.save_pretrained(hf_runtime.ADAPTER_DIR)  # saved after every epoch so a long run is not lost
        RESULTS.mkdir(exist_ok=True)
        report = {
            "completed_epochs": epoch, "finished": epoch == CONFIG["epochs"],
            "date": datetime.now().isoformat(timespec="seconds"), "base_model": hf_runtime.BASE_MODEL,
            "method": "LoRA (no quantization)", "config": CONFIG,
            "parameters": {"total": total, "trainable": trainable, "trainable_percent": round(100 * trainable / total, 3)},
            "data": {"train": len(train), "validation": len(validation)},
            "hardware": {"cpu": platform.processor(), "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
                         "gpu_used": False, "precision": "bfloat16 weights, float32 compute", "torch": torch.__version__,
                         "peak_process_ram_gb": round(peak / 2**30, 2)},
            "training_seconds": round(time.time() - started), "optimizer_steps": step,
            "final_train_loss": round(sum(s["loss"] for s in history["steps"] if s["epoch"] == epoch)
                                      / sum(s["epoch"] == epoch for s in history["steps"]), 4),
            "history": history,
        }
        (RESULTS / "training.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("DONE: adapter saved to", hf_runtime.ADAPTER_DIR)


if __name__ == "__main__":
    main()
