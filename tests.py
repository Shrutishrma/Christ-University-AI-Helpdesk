"""tests.py - checks that do not need Ollama (embeddings are replaced by a fake).
Run:  .\\.venv\\Scripts\\python.exe tests.py
"""
import hashlib
import tempfile
from pathlib import Path

import chromadb
from docx import Document

import database
import llm
import monitoring
import rag


def fake_embed(texts):
    """Deterministic bag-of-words vectors so retrieval can be tested without a model."""
    vectors = []
    for text in texts:
        vec = [0.0] * 256
        for word in monitoring.content_words(text):
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % 256] += 1.0
        vectors.append(vec)
    return vectors


def test_loading_and_chunking(tmp):
    (tmp / "a.txt").write_text("Attendance rule.\n\n" + "Exam text. " * 300, encoding="utf-8")
    doc = Document()
    doc.add_paragraph("Scholarship form details.")
    doc.save(tmp / "b.docx")
    assert "Attendance" in rag.extract_text(tmp / "a.txt")
    assert "Scholarship" in rag.extract_text(tmp / "b.docx")
    chunks = rag.chunk_text(rag.extract_text(tmp / "a.txt"))
    assert len(chunks) > 1 and all(len(c) <= rag.CHUNK_SIZE + rag.CHUNK_OVERLAP + 2 for c in chunks)
    long_text = " ".join(f"Sentence number {i} about attendance rules." for i in range(200))
    for chunk in rag.chunk_text(long_text):  # chunks must start and end on whole words, not mid-word
        assert chunk.split()[0] in {"Sentence", "number", "about", "attendance", "rules.", "of", "for"} or chunk.split()[0].isdigit()
    for chunk in rag.chunk_text(long_text):  # overlap must not duplicate text inside one chunk
        assert chunk.count(chunk[:40]) == 1
    assert rag.display_name("christ_student_handbook_2026.pdf") == "Student Handbook 2026"


def test_pdf_loading(tmp):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    with open(tmp / "x.pdf", "wb") as f:
        writer.write(f)
    assert rag.extract_text(tmp / "x.pdf").strip() == ""  # loads without error (blank page)


def test_retrieval(tmp):
    tmp.mkdir()
    llm.embed = fake_embed  # replace the real embedding call
    collection = chromadb.EphemeralClient().get_or_create_collection("test_collection", metadata={"hnsw:space": "cosine"})
    (tmp / "att.txt").write_text("Minimum attendance of 75 percent is required for examinations.")
    (tmp / "it.txt").write_text("Reset your password using the student portal forgot password option.")
    indexed, errors = rag.sync_knowledge_base(collection, tmp)
    assert not errors and {"att.txt", "it.txt"} <= set(indexed)
    assert rag.sync_knowledge_base(collection, tmp)[0] == []  # unchanged files are not re-indexed
    result = rag.retrieve("what attendance is required", 2, 0.95, collection)
    assert result["chunks"][0]["source"] == "att.txt"
    assert rag.retrieve("quantum chromodynamics lagrangian", 2, 0.5, collection)["count"] == 0  # irrelevant -> nothing


def test_database_and_scores(tmp):
    db = tmp / "t.db"
    retrieval = {"count": 1, "sources": ["att.txt"], "best_distance": 0.2}
    chunks = [{"text": "Minimum attendance is 75 percent.", "source": "att.txt", "distance": 0.2}]
    scores = monitoring.score_answer("What attendance is needed?", "Attendance must be 80 percent.", chunks)
    assert scores["unsupported_numbers"] == ["80"]  # invented number is caught
    rid = database.log_interaction("Gemma 3 (1B)", "q", "a", 1.5, retrieval, scores, db_path=db)
    database.save_feedback(rid, 1, db_path=db)
    database.save_rating(rid, 4, 5, 3, db_path=db)
    row = database.fetch_all("SELECT * FROM interactions i JOIN feedback f ON f.interaction_id=i.id", db_path=db)[0]
    assert row["vote"] == 1 and row["model"] == "Gemma 3 (1B)"


def test_pdf_pages(tmp):
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    assert rag.extract_pages(tmp / "x.pdf") == []  # blank pages are skipped, no crash


def test_evaluation_judging():
    item = {"id": "Q1", "kind": "in_scope", "question": "What attendance is needed?", "expected_any": ["75"],
            "expected_source": "att.txt"}
    retrieval = {"count": 1, "sources": ["att.txt"],
                 "chunks": [{"text": "Minimum attendance is 75 percent.", "source": "att.txt"}]}
    original = llm.generate_answer
    llm.generate_answer = lambda model, q, chunks: {"answer": "You need 75 percent.", "latency_s": 1.0, "error": None}
    row = monitoring.evaluate_question(item, "Gemma 3 (1B)", retrieval)
    assert row["retrieval_hit"] == 1 and row["answer_correct"] == 1 and row["refused"] == 0
    llm.generate_answer = lambda model, q, chunks: {"answer": "You need 60 percent.", "latency_s": 1.0, "error": None}
    assert monitoring.evaluate_question(item, "Gemma 3 (1B)", retrieval)["answer_correct"] == 0
    llm.generate_answer = original  # restore the real function for later tests
    off_topic = {"id": "Q10", "kind": "out_of_scope", "question": "World cup?", "expected_any": [], "expected_source": None}
    empty = {"count": 0, "sources": [], "chunks": []}
    assert monitoring.evaluate_question(off_topic, "Gemma 3 (1B)", empty)["refused"] == 1  # refuses without LLM
    assert all(q["kind"] in ("in_scope", "out_of_scope") for q in monitoring.load_eval_questions())


def test_ollama_unavailable():
    import ollama
    llm.client = ollama.Client(host="http://localhost:59999", timeout=2)  # nothing listens here
    installed, error = llm.installed_models()
    assert not installed and "Ollama is not running" in error
    result = llm.generate_answer("Llama 3.2 (3B)", "q", [{"text": "t", "source": "s"}])
    assert result["answer"] is None and "Ollama is not running" in result["error"]


def test_api():
    """HTTP layer (runs after test_ollama_unavailable, so Ollama counts as down). Nothing here writes to the database."""
    import io

    import pandas as pd
    from fastapi.testclient import TestClient

    import api
    client = TestClient(api.app)
    status = client.get("/api/status").json()
    assert "Ollama is not running" in status["ollama_error"] and len(status["models"]) == 3
    assert client.post("/api/chat", json={"question": "hi", "model": "No such model"}).status_code == 400
    assert client.post("/api/rating", json={"interaction_id": 1, "relevance": 9, "faithfulness": 1,
                                            "completeness": 1}).status_code == 422  # ratings are 1-5
    assert client.post("/api/evaluation/run", json={"models": []}).status_code == 400
    refused = client.post("/api/documents", files={"files": ("notes.exe", io.BytesIO(b"x"))}).json()
    assert "Only PDF" in refused[0]["error"]
    assert api.records(pd.DataFrame({"a": [1.0, float("nan")]})) == [{"a": 1.0}, {"a": None}]  # NaN -> null
    runs = client.get("/api/evaluation").json()["runs"]
    for run in runs:
        ids = [q["id"] for q in run["questions"]]
        assert ids == sorted(ids, key=lambda i: int(i[1:]))  # Q2 comes before Q10


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        test_loading_and_chunking(tmp)
        print("ok loading + chunking (TXT, DOCX)")
        test_pdf_loading(tmp)
        print("ok PDF loading")
        test_retrieval(tmp / "kb")
        print("ok indexing + retrieval + relevance filter")
        test_pdf_pages(tmp)
        test_database_and_scores(tmp)
        print("ok SQLite logging + automated scores")
        test_evaluation_judging()
        print("ok evaluation judging (hit / correct / refusal)")
    test_ollama_unavailable()
    print("ok Ollama-unavailable handling")
    test_api()
    print("ok API endpoints (validation, errors, JSON)")
    print("All tests passed")
