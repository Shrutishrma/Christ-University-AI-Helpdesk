"""api.py - FastAPI backend. Exposes the RAG pipeline, the three models and the LLMOps data to the React frontend.

All logic lives in rag.py, llm.py, monitoring.py and database.py; this file only turns them into HTTP endpoints.
In production it also serves the built frontend (frontend/dist), so one command starts everything.
"""
import json
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import database
import hf_runtime
import llm
import monitoring
import rag

app = FastAPI(title="Christ University Student Helpdesk API")
DIST = Path(__file__).parent / "frontend" / "dist"


class Settings(BaseModel):
    top_k: int = Field(rag.DEFAULT_TOP_K, ge=1, le=8)
    max_distance: float = Field(rag.DEFAULT_MAX_DISTANCE, ge=0.2, le=0.9)


class ChatRequest(Settings):
    question: str = Field(min_length=1, max_length=1000)
    model: str


class CompareRequest(Settings):
    question: str = Field(min_length=1, max_length=1000)


class FeedbackRequest(BaseModel):
    interaction_id: int
    vote: int = Field(ge=-1, le=1)


class RatingRequest(BaseModel):
    interaction_id: int
    relevance: int = Field(ge=1, le=5)
    faithfulness: int = Field(ge=1, le=5)
    completeness: int = Field(ge=1, le=5)


class EvaluationRequest(Settings):
    models: list[str]


# ---------- helpers ----------
def records(df):
    """DataFrame -> list of dicts with NaN converted to null (valid JSON)."""
    return json.loads(df.to_json(orient="records"))


def run_retrieval(question, settings):
    """Retrieve context once (shared by all models). Errors are returned, not raised."""
    try:
        return rag.retrieve(question, settings.top_k, settings.max_distance)
    except Exception as exc:
        message = str(exc) if isinstance(exc, LookupError) else llm.friendly_error(exc, llm.EMBEDDING_MODEL)
        return {"chunks": [], "count": 0, "sources": [], "best_distance": None, "error": message}


def source_label(chunk):
    page = f" · p. {chunk['page']}" if chunk.get("page") else ""
    return f"{rag.display_name(chunk['source'])}{page}"


def answer_with_model(question, model_name, retrieval, mode="chat", comparison_id=None):
    """Generate (or refuse) an answer, score it automatically and log everything to SQLite."""
    if retrieval.get("error"):
        result = {"answer": None, "latency_s": 0.0, "error": retrieval["error"]}
    elif retrieval["count"] == 0:
        # Nothing relevant was found: do NOT ask the LLM, it would only guess.
        result = {"answer": llm.NOT_FOUND_MESSAGE, "latency_s": 0.0, "error": None}
    else:
        result = llm.generate_answer(model_name, question, retrieval["chunks"])
    scores = monitoring.score_answer(question, result["answer"], retrieval["chunks"])
    interaction_id = database.log_interaction(model_name, question, result["answer"], result["latency_s"],
                                              retrieval, scores, result["error"], mode, comparison_id)
    # A failed answer shows no sources: they would suggest the answer was derived from them.
    chunks = [] if result["error"] else [{**c, "label": source_label(c)} for c in retrieval["chunks"]]
    return {"id": interaction_id, "model": model_name, "content": result["answer"], "error": result["error"],
            "latency_s": round(result["latency_s"], 1), "chunks": chunks, "scores": scores}


def check_model(name):
    if name not in llm.MODELS and name not in hf_runtime.NAMES:
        raise HTTPException(400, f"Unknown model '{name}'.")


# ---------- background indexing ----------
index_state = {"running": False, "synced": False, "errors": {}}
index_lock = threading.Lock()


def sync_in_background():
    """Index new or changed files in data/knowledge_base without blocking the server."""
    with index_lock:
        if index_state["running"]:
            return
        index_state["running"] = True

    def work():
        try:
            _, errors = rag.sync_knowledge_base()
            index_state["errors"] = errors
            index_state["synced"] = not errors  # a missing model is retried on the next status check
        finally:
            index_state["running"] = False

    threading.Thread(target=work, daemon=True).start()


# ---------- status ----------
@app.get("/api/status")
def status():
    installed, ollama_error = llm.installed_models()
    if not ollama_error and not index_state["synced"]:
        sync_in_background()
    docs = rag.list_documents()
    return {
        "ollama_error": ollama_error,
        "models": [{"name": name, "tag": tag, "installed": llm.is_installed(tag, installed)}
                   for name, tag in llm.MODELS.items()],
        "peft_models": [{"name": name, "tag": hf_runtime.BASE_MODEL, "installed": hf_runtime.available(name)}
                        for name in hf_runtime.NAMES],
        "embedding": {"tag": llm.EMBEDDING_MODEL, "installed": llm.is_installed(llm.EMBEDDING_MODEL, installed)},
        "knowledge_base": {"documents": len(docs), "passages": sum(docs.values())},
        "indexing": index_state["running"],
        "index_errors": index_state["errors"],
        "defaults": {"top_k": rag.DEFAULT_TOP_K, "max_distance": rag.DEFAULT_MAX_DISTANCE},
    }


# ---------- chat and comparison ----------
@app.post("/api/chat")
def chat(request: ChatRequest):
    check_model(request.model)
    retrieval = run_retrieval(request.question, request)
    return answer_with_model(request.question, request.model, retrieval)


@app.post("/api/compare")
def compare(request: CompareRequest):
    retrieval = run_retrieval(request.question, request)
    comparison_id = uuid.uuid4().hex[:8]
    results = [answer_with_model(request.question, name, retrieval, "comparison", comparison_id) for name in llm.MODELS]
    return {"question": request.question, "results": results,
            "chunks": [{**c, "label": source_label(c)} for c in retrieval["chunks"]]}


@app.post("/api/feedback")
def feedback(request: FeedbackRequest):
    database.save_feedback(request.interaction_id, request.vote)
    return {"ok": True}


@app.post("/api/rating")
def rating(request: RatingRequest):
    database.save_rating(request.interaction_id, request.relevance, request.faithfulness, request.completeness)
    return {"ok": True}


# ---------- knowledge base ----------
@app.get("/api/documents")
def documents():
    docs = rag.list_documents()
    return [{"file": name, "title": rag.display_name(name), "passages": count}
            for name, count in sorted(docs.items(), key=lambda item: rag.display_name(item[0]))]


@app.post("/api/documents")
def upload_documents(files: list[UploadFile] = File(...)):
    """Save uploaded files into the knowledge base folder and index them immediately."""
    results = []
    for upload in files:
        name = Path(upload.filename or "").name
        if Path(name).suffix.lower() not in rag.SUPPORTED:
            results.append({"file": name, "error": "Only PDF, DOCX and TXT files are supported."})
            continue
        target = rag.KNOWLEDGE_DIR / name
        target.write_bytes(upload.file.read())
        try:
            results.append({"file": name, "passages": rag.index_file(target)})
        except Exception as exc:
            results.append({"file": name, "error": llm.friendly_error(exc, llm.EMBEDDING_MODEL)})
    return results


@app.delete("/api/documents/{name}")
def delete_document(name: str):
    rag.delete_document(Path(name).name)
    return {"ok": True}


@app.post("/api/documents/rescan")
def rescan():
    index_state["synced"] = False
    sync_in_background()
    return {"ok": True}


# ---------- evaluation ----------
eval_state = {"running": False, "progress": 0.0, "text": "", "error": None, "run_id": None}


def evaluation_runs():
    """All stored evaluation runs: settings, per-model results, findings and per-question outcomes."""
    df = monitoring.evaluation_df()
    if df.empty:
        return []
    question_text = {q["id"]: q["question"] for q in monitoring.load_eval_questions()}
    summary = monitoring.evaluation_summary(df)
    runs = []
    for run_id in dict.fromkeys(summary["run"]):
        current = summary[summary["run"] == run_id]
        rows = df[df["run_id"] == run_id].sort_values("question_id", key=lambda ids: ids.str[1:].astype(int))  # Q2 before Q10
        per_question = {}
        for _, row in rows.iterrows():
            passed = row["answer_correct"] == 1 if row["kind"] == "in_scope" else row["refused"] == 1
            entry = per_question.setdefault(row["question_id"], {
                "id": row["question_id"], "kind": row["kind"], "question": question_text.get(row["question_id"], ""),
                "results": {}})
            entry["results"][row["model"]] = {"pass": bool(passed), "latency_s": round(row["latency_s"], 1),
                                              "answer": row["answer"] or row["error"]}
        runs.append({
            "run_id": run_id, "date": current["date"].iloc[0], "config": json.loads(rows["config"].iloc[0]),
            "summary": records(current.drop(columns=["run", "date"])),
            "findings": monitoring.interpret(current),
            "questions": list(per_question.values()),
        })
    return runs


@app.get("/api/evaluation")
def evaluation():
    questions = monitoring.load_eval_questions()
    return {"questions": [{k: q[k] for k in ("id", "kind", "question", "expected_any", "evidence") if k in q}
                          for q in questions],
            "runs": evaluation_runs(), "state": eval_state}


@app.post("/api/evaluation/run")
def start_evaluation(request: EvaluationRequest):
    for name in request.models:
        check_model(name)
    if not request.models:
        raise HTTPException(400, "Choose at least one model.")
    with index_lock:
        if eval_state["running"]:
            raise HTTPException(409, "An evaluation is already running.")
        eval_state.update(running=True, progress=0.0, text="Starting…", error=None, run_id=None)

    def progress(fraction, text):
        eval_state.update(progress=round(fraction, 3), text=text)

    def work():
        try:
            eval_state["run_id"] = monitoring.run_evaluation(request.models, monitoring.load_eval_questions(),
                                                             request.top_k, request.max_distance, progress)
        except Exception as exc:
            eval_state["error"] = str(exc) if isinstance(exc, LookupError) else llm.friendly_error(exc, llm.EMBEDDING_MODEL)
        finally:
            eval_state["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return eval_state


@app.get("/api/evaluation/progress")
def evaluation_progress():
    return eval_state


# ---------- PEFT and model information ----------
FINETUNE = Path(__file__).parent / "finetune"


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


@app.get("/api/peft")
def peft_report():
    """Everything shown on the PEFT page comes from files written by the training run and from stored evaluations."""
    report_file = FINETUNE / "results" / "training.json"
    adapter_file = hf_runtime.ADAPTER_DIR / "adapter_model.safetensors"
    train, validation = read_jsonl(FINETUNE / "data" / "train.jsonl"), read_jsonl(FINETUNE / "data" / "validation.jsonl")
    comparison = next((run for run in evaluation_runs()
                       if {row["model"] for row in run["summary"]} == set(hf_runtime.NAMES)), None)
    return {
        "training": json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else None,
        "adapter_mb": round(adapter_file.stat().st_size / 1e6, 2) if adapter_file.exists() else None,
        "models": {name: hf_runtime.available(name) for name in hf_runtime.NAMES},
        "dataset": {"train": len(train), "validation": len(validation),
                    "refusals": sum(e["type"] == "refusal" for e in train + validation),
                    "held_out": len(monitoring.load_eval_questions()),
                    "samples": [{"question": e["question"], "answer": e["answer"], "type": e["type"],
                                 "sources": [c["source"] for c in e["chunks"]]} for e in train[:4]]},
        "comparison": comparison,
    }


@app.get("/api/models")
def model_information():
    """Configuration of the installed Ollama models, read from Ollama itself."""
    try:
        sizes = {m.model: m.size for m in llm.client.list().models}
        result = []
        for name, tag in [*llm.MODELS.items(), ("EmbeddingGemma (retrieval)", llm.EMBEDDING_MODEL)]:
            size = sizes.get(tag) or sizes.get(f"{tag}:latest")
            if not size:
                continue
            shown = llm.client.show(tag)
            info = shown.modelinfo or {}
            value = lambda suffix: next((v for k, v in info.items() if k.endswith(suffix)), None)
            result.append({"name": name, "tag": tag, "family": shown.details.family,
                           "parameters": info.get("general.parameter_count"),
                           "quantization": shown.details.quantization_level,
                           "context_length": value(".context_length"), "layers": value(".block_count"),
                           "embedding_length": value(".embedding_length"), "size_gb": round(size / 1e9, 2)})
        return {"models": result, "error": None}
    except Exception as exc:
        return {"models": [], "error": llm.friendly_error(exc)}


# ---------- monitoring ----------
@app.get("/api/monitoring")
def monitoring_data():
    df = monitoring.interactions_df()
    if df.empty:
        return {"empty": True}
    ok = df[df["error"].isna()]
    generated = ok[ok["latency_s"] > 0]  # refusals without an LLM call have latency 0 and are excluded
    votes = df["vote"].dropna()
    summary = monitoring.model_summary(df)
    columns = ["id", "created_at", "mode", "model", "question", "latency_s", "chunks_retrieved", "best_distance",
               "faithfulness", "relevance", "vote"]
    return {
        "empty": False,
        "kpis": {"answers": len(df),
                 "avg_latency_s": None if generated.empty else round(generated["latency_s"].mean(), 1),
                 "thumbs_up_rate": float((votes == 1).mean()) if len(votes) else None,
                 "errors": int(df["error"].notna().sum())},
        "models": [] if summary.empty else records(summary.reset_index()),
        "retrieval": {"avg_chunks": round(df["chunks_retrieved"].mean(), 1),
                      "no_context_rate": float((df["chunks_retrieved"] == 0).mean()),
                      "avg_best_distance": round(df["best_distance"].mean(), 2)},
        "recent": records(df[columns].head(50)),
        "errors": records(df[df["error"].notna()][["created_at", "model", "question", "error"]].head(50)),
    }


# ---------- serve the built frontend (after `npm run build`) ----------
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def frontend(path: str):
        file = DIST / path
        return FileResponse(file if path and file.is_file() else DIST / "index.html")
