"""monitoring.py - automated answer checks and the queries behind the LLMOps dashboard.

IMPORTANT: the automated scores are simple word-overlap heuristics. They are cheap, repeatable
signals (good for spotting problems), NOT a judgement of quality. Real quality is measured by the
human 1-5 ratings that are stored separately in the `ratings` table.
"""
import json
import re
import uuid
from pathlib import Path

import pandas as pd

import database
import llm
import rag

STOPWORDS = set("""the a an and or of to in on for with is are was were be been being this that these those it its
as at by from can may will shall should would could not no yes you your i we they he she them our their what
which who whom how when where why do does did have has had if then than also any all about into more most""".split())


def content_words(text):
    """Lower-case words of 3+ letters that are not stopwords."""
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOPWORDS}


def numbers_in(text):
    """Numbers like 75, 2,500 or 12.5 found in a text (list markers such as '1.' are ignored)."""
    text = re.sub(r"(?m)^\s*[*-]*\s*\d+[.)]\s", "", text).replace(",", "")
    return {n.rstrip(".") for n in re.findall(r"\d+(?:\.\d+)?", text)}


def score_answer(question, answer, chunks):
    """Automated checks on one answer. Returns None-valued scores for refusals / empty answers.

    faithfulness = share of the answer's content words that also appear in the retrieved context
    relevance    = share of the question's content words that the answer mentions
    unsupported_numbers = numbers in the answer that appear nowhere in the context (possible invention)
    """
    if not answer or answer.startswith(llm.NOT_FOUND_MESSAGE[:40]):
        return {"faithfulness": None, "relevance": None, "unsupported_numbers": []}
    context = " ".join(c["text"] for c in chunks)
    answer_words, question_words = content_words(answer), content_words(question)
    faithfulness = len(answer_words & content_words(context)) / len(answer_words) if answer_words else None
    relevance = len(question_words & answer_words) / len(question_words) if question_words else None
    return {
        "faithfulness": round(faithfulness, 3) if faithfulness is not None else None,
        "relevance": round(relevance, 3) if relevance is not None else None,
        "unsupported_numbers": sorted(numbers_in(answer) - numbers_in(context)),
    }


# ---------- Dashboard queries ----------
def interactions_df():
    """All logged answers joined with feedback and human ratings, as a DataFrame."""
    rows = database.fetch_all("""
        SELECT i.*, f.vote, r.relevance AS h_relevance, r.faithfulness AS h_faithfulness,
               r.completeness AS h_completeness
        FROM interactions i
        LEFT JOIN feedback f ON f.interaction_id = i.id
        LEFT JOIN ratings r ON r.interaction_id = i.id
        ORDER BY i.id DESC""")
    return pd.DataFrame(rows)


def model_summary(df):
    """One row per model: usage, latency, automated scores, feedback and human ratings."""
    ok = df[df["error"].isna()]
    if ok.empty:
        return pd.DataFrame()
    summary = ok.groupby("model").agg(
        answers=("id", "count"),
        avg_latency_s=("latency_s", "mean"),
        auto_faithfulness=("faithfulness", "mean"),
        auto_relevance=("relevance", "mean"),
        thumbs_up=("vote", lambda v: (v == 1).sum()),
        thumbs_down=("vote", lambda v: (v == -1).sum()),
        human_relevance=("h_relevance", "mean"),
        human_faithfulness=("h_faithfulness", "mean"),
        human_completeness=("h_completeness", "mean"),
    ).round(2)
    summary["errors"] = df[df["error"].notna()].groupby("model").size().reindex(summary.index).fillna(0).astype(int)
    return summary


# ---------- Automated evaluation (fixed test set with known answers) ----------
EVAL_FILE = Path(__file__).parent / "data" / "eval_questions.json"


def load_eval_questions():
    return json.loads(EVAL_FILE.read_text(encoding="utf-8"))


REFUSAL_PHRASES = ("context does not", "context doesn't", "not mentioned in", "not provided in the context",
                   "does not contain", "no information about")


def is_refusal(answer, retrieval_count):
    """True when nothing relevant was retrieved or the model itself said the answer is not available."""
    text = (answer or "").lower()
    return (retrieval_count == 0 or llm.NOT_FOUND_MESSAGE[:40].lower() in text
            or any(phrase in text for phrase in REFUSAL_PHRASES))


def contains_fact(answer, fact):
    """True if the expected fact appears as a whole value: '5' must not match inside '15' or '95%'."""
    clean = lambda text: re.sub(r"\s+", " ", text.replace("\u2013", "-").replace("*", "")).lower()
    before = r"(?<![\w])(?<!\d[.,:])" if fact[0].isalnum() else ""
    after = r"(?![\w])(?![.,:]\d)" if fact[-1].isdigit() else ""
    return re.search(before + re.escape(clean(fact)) + after, clean(answer)) is not None


def evaluate_question(item, model_name, retrieval):
    """Run one test question on one model and judge it with simple, objective rules.

    in_scope     : retrieval_hit  = the expected source document was among the retrieved chunks
                   answer_correct = the answer contains at least one of the expected facts
    out_of_scope : refused        = the system declined instead of answering
    """
    if retrieval["count"] == 0:  # same shortcut as the chat: no context -> no LLM call
        result = {"answer": llm.NOT_FOUND_MESSAGE, "latency_s": 0.0, "error": None}
    else:
        result = llm.generate_answer(model_name, item["question"], retrieval["chunks"])
    answer = result["answer"] or ""
    refused = is_refusal(answer, retrieval["count"])
    scores = score_answer(item["question"], result["answer"], retrieval["chunks"])
    row = {"model": model_name, "question_id": item["id"], "kind": item["kind"], "refused": int(refused),
           "latency_s": result["latency_s"], "answer": answer, "error": result["error"],
           "unsupported_numbers": len(scores["unsupported_numbers"]),
           "faithfulness": scores["faithfulness"], "relevance": scores["relevance"],
           "retrieval_hit": None, "answer_correct": None}
    if item["kind"] == "in_scope":
        row["retrieval_hit"] = int(item["expected_source"] in retrieval["sources"])
        row["answer_correct"] = int(not refused and not result["error"]
                                    and any(contains_fact(answer, fact) for fact in item["expected_any"]))
    return row


def run_evaluation(model_names, questions, top_k, max_distance, progress=None):
    """Evaluate every model on every question using the SAME retrieved context. Returns the run id."""
    run_id = uuid.uuid4().hex[:8]
    config = {"top_k": top_k, "max_distance": max_distance, "chunk_size": rag.CHUNK_SIZE,
              "chunk_overlap": rag.CHUNK_OVERLAP, "embedding_model": llm.EMBEDDING_MODEL,
              "questions": len(questions)}
    steps, done = len(questions) * len(model_names), 0
    for item in questions:
        retrieval = rag.retrieve(item["question"], top_k, max_distance)  # retrieved once, shared by all models
        for model_name in model_names:
            row = evaluate_question(item, model_name, retrieval)
            database.log_evaluation(run_id, config, **row)
            done += 1
            if progress:
                progress(done / steps, f"{model_name} - {item['id']} ({done}/{steps})")
    return run_id


def evaluation_df():
    """All evaluation rows as a DataFrame (newest first)."""
    return pd.DataFrame(database.fetch_all("SELECT * FROM evaluations ORDER BY id DESC"))


def evaluation_summary(df):
    """Per run and model: accuracy, retrieval hit rate, refusal rate, latency, unsupported numbers."""
    rows = []
    for (run_id, model), group in df.groupby(["run_id", "model"]):
        in_scope, out_scope = group[group["kind"] == "in_scope"], group[group["kind"] == "out_of_scope"]
        generated = group[group["latency_s"] > 0]
        rows.append({
            "run": run_id, "model": model, "date": group["created_at"].iloc[0],
            "answer accuracy": in_scope["answer_correct"].mean() if len(in_scope) else None,
            "retrieval hit rate": in_scope["retrieval_hit"].mean() if len(in_scope) else None,
            "correct refusals": out_scope["refused"].mean() if len(out_scope) else None,
            "avg time (s)": generated["latency_s"].mean() if len(generated) else None,
            # the median is not distorted by one stalled answer (for example if the computer went to sleep)
            "median time (s)": generated["latency_s"].median() if len(generated) else None,
            "numbers not in context": int(group["unsupported_numbers"].sum()),
            "faithfulness": group["faithfulness"].mean(),
            "relevance": group["relevance"].mean(),
            "errors": int(group["error"].notna().sum()),
            "questions": len(group),
        })
    return pd.DataFrame(rows).sort_values("date", ascending=False).round(2)


def interpret(summary):
    """Plain-language findings computed ONLY from the measured numbers of the selected run."""
    ok = summary[summary["errors"] < summary["questions"]]
    if ok.empty:
        return ["No successful answers in this run, so nothing can be concluded."]
    notes = []
    best = ok.loc[ok["answer accuracy"].idxmax()]
    fastest = ok.loc[ok["median time (s)"].idxmin()]
    notes.append(f"Most accurate on this test set: **{best['model']}** ({best['answer accuracy']:.0%} of in-scope questions).")
    notes.append(f"Fastest: **{fastest['model']}** (median {fastest['median time (s)']:.1f} s per generated answer).")
    for _, row in ok[ok["avg time (s)"] > 3 * ok["median time (s)"]].iterrows():
        notes.append(f"{row['model']} has an average of {row['avg time (s)']:.0f} s against a median of "
                     f"{row['median time (s)']:.1f} s: at least one answer was stalled, so compare medians.")
    if len(ok) > 1 and best["model"] != fastest["model"]:
        notes.append("The most accurate model is not the fastest, so there is a speed/accuracy trade-off on this hardware.")
    for _, row in ok.iterrows():
        if row["numbers not in context"] > 0:
            notes.append(f"{row['model']} wrote {row['numbers not in context']} number(s) that do not appear in the "
                         "retrieved text; check these answers for invented figures.")
    hit = ok["retrieval hit rate"].iloc[0]
    notes.append(f"Retrieval found the expected source document for {hit:.0%} of in-scope questions "
                 "(this is the same for every model, because retrieval does not depend on the LLM).")
    notes.append(f"Based on only {int(ok['questions'].iloc[0])} questions: treat differences of one question as noise.")
    return notes
