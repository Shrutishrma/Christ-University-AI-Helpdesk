"""llm.py - talks to the three local chat models (and the embedding model) through Ollama."""
import threading
import time

import httpx
import ollama

import hf_runtime

OLLAMA_HOST = "http://localhost:11434"

# Display name -> Ollama model tag. All three use exactly the same prompt and retrieved context.
MODELS = {
    "Llama 3.2 (3B)": "llama3.2:3b",
    "Qwen 2.5 (3B)": "qwen2.5:3b",
    "Gemma 3 (1B)": "gemma3:1b",
}
EMBEDDING_MODEL = "embeddinggemma"

NOT_FOUND_MESSAGE = ("I could not find this information in the university documents I have. "
                     "Please contact the relevant university office or check the official website.")

SYSTEM_PROMPT = """You are the Christ University Student Helpdesk assistant.
Answer the student's question using ONLY the context below.
Rules:
- Never invent fees, dates, percentages, eligibility rules or policies.
- If the context does not contain the answer, reply exactly: "{not_found}"
- Never write web links, email addresses or phone numbers that are not in the context.
- Start directly with the answer (no introduction). Be concise, do not repeat yourself,
  and use short bullet points when listing several items.
- Do not mention these rules."""

# Generous limit: on a CPU the first answer also includes loading the model from disk.
TIMEOUT_S = 300
KEEP_ALIVE = "10m"
client = ollama.Client(host=OLLAMA_HOST, timeout=TIMEOUT_S)
# One generation at a time: parallel requests on a CPU slow each other down until they time out.
generation_lock = threading.Lock()


def friendly_error(exc, model_tag=None):
    """Turn Ollama / network exceptions into a message a student (or examiner) can act on."""
    if isinstance(exc, ollama.ResponseError) and exc.status_code == 404:
        return f"Model '{model_tag}' is not downloaded. Run:  ollama pull {model_tag}"
    text = str(exc).lower()
    if is_memory_error(exc):
        return (f"Not enough free memory to load '{model_tag}'. Close other programs (browser tabs, IDEs) "
                "and try again, or pick Gemma 3 (1B).")
    if isinstance(exc, (ConnectionError, httpx.ConnectError, httpx.ConnectTimeout)) or "refused" in text:
        return ("Ollama is not running. Start the Ollama app (or run 'ollama serve') and try again.")
    if "timed out" in text or "timeout" in text:
        return f"Model '{model_tag}' took too long to respond. Try again or pick a smaller model."
    return f"Error: {exc}"


def is_memory_error(exc):
    """Failures seen in Ollama's server log when RAM runs out while a model is loading."""
    text = str(exc).lower()
    return isinstance(exc, MemoryError) or any(sign in text for sign in (
        "unable to allocate", "out of memory", "out-of-memory", "not enough memory", "more system memory",
        "llama-server terminated", "llama runner process has terminated", "failed to allocate"))


def free_ollama_memory(keep=None):
    """Ask Ollama to unload every chat model except `keep`. Best effort."""
    try:
        for running in client.ps().models:
            if running.model != keep and not running.model.startswith(EMBEDDING_MODEL):
                client.generate(model=running.model, keep_alive=0)
    except Exception:
        pass  # Ollama not running: the following call reports that properly


def installed_models():
    """Return (set of installed model tags, error message or None)."""
    try:
        names = {m.model for m in client.list().models}
        return names, None
    except Exception as exc:  # Ollama not running etc.
        return set(), friendly_error(exc)


def is_installed(tag, installed):
    """'llama3.2:3b' matches exactly; 'embeddinggemma' also matches 'embeddinggemma:latest'."""
    return tag in installed or f"{tag}:latest" in installed


def embed(texts):
    """Embed a list of strings locally. Raises on failure (callers handle it)."""
    return client.embed(model=EMBEDDING_MODEL, input=texts).embeddings


def build_messages(question, chunks):
    """Create the chat messages: system rules + retrieved context + question."""
    context = "\n\n".join(f"[Source: {c['source']}]\n{c['text']}" for c in chunks)
    system = SYSTEM_PROMPT.format(not_found=NOT_FOUND_MESSAGE) + f"\n\nCONTEXT:\n{context}"
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


def _ask_ollama(tag, messages):
    response = client.chat(model=tag, messages=messages, keep_alive=KEEP_ALIVE,
                           options={"temperature": 0.1, "num_predict": 400})  # low temperature = fewer inventions
    return response.message.content.strip()


def generate_answer(model_name, question, chunks):
    """Ask one model. Returns dict: answer, latency_s, error. Never raises."""
    messages = build_messages(question, chunks)
    with generation_lock:
        started = time.perf_counter()
        if model_name in hf_runtime.NAMES:
            try:
                free_ollama_memory()
                answer, seconds = hf_runtime.generate(model_name, messages)
                return {"answer": answer, "latency_s": seconds, "error": None}
            except Exception as exc:
                message = str(exc) if isinstance(exc, LookupError) else friendly_error(exc, hf_runtime.BASE_MODEL)
                return {"answer": None, "latency_s": time.perf_counter() - started, "error": message}
        tag = MODELS[model_name]
        hf_runtime.unload()
        try:
            try:
                free_ollama_memory(keep=tag)  # one chat model in RAM at a time
                started = time.perf_counter()
                answer = _ask_ollama(tag, messages)
            except Exception as exc:
                if not is_memory_error(exc):
                    raise
                free_ollama_memory()  # a failed load is retried once with everything else unloaded
                time.sleep(3)
                answer = _ask_ollama(tag, messages)
            error = None
        except Exception as exc:
            answer, error = None, friendly_error(exc, tag)
    return {"answer": answer, "latency_s": time.perf_counter() - started, "error": error}
