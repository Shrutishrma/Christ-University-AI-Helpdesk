"""database.py - SQLite storage for LLMOps logs, feedback and human ratings.

Three tables:
  interactions : one row per answer (question, answer, model, latency, retrieval info, automated scores, error)
  feedback     : thumbs up / down given by the student for an interaction
  ratings      : human 1-5 ratings (relevance / faithfulness / completeness) used in the comparison experiment
  evaluations  : one row per (test question, model) of an automated evaluation run, with the settings used
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "helpdesk.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS interactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    mode TEXT NOT NULL,              -- 'chat' or 'comparison'
    comparison_id TEXT,              -- same value for the 3 answers of one comparison run
    model TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT,
    latency_s REAL,
    chunks_retrieved INTEGER,
    best_distance REAL,              -- cosine distance of the best chunk (lower = more similar)
    sources TEXT,                    -- JSON list of source file names
    faithfulness REAL,               -- automated: share of answer terms found in the context
    relevance REAL,                  -- automated: share of question terms covered by answer
    unsupported_numbers TEXT,        -- JSON list of numbers in the answer that are not in the context
    error TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    interaction_id INTEGER PRIMARY KEY,
    vote INTEGER NOT NULL,           -- 1 = thumbs up, -1 = thumbs down
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ratings (
    interaction_id INTEGER PRIMARY KEY,
    relevance INTEGER, faithfulness INTEGER, completeness INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    config TEXT,                     -- JSON: top_k, max_distance, chunk size, embedding model ...
    model TEXT NOT NULL,
    question_id TEXT NOT NULL,
    kind TEXT NOT NULL,              -- 'in_scope' (answer expected) or 'out_of_scope' (must refuse)
    retrieval_hit INTEGER,           -- expected source document was retrieved (in_scope only)
    answer_correct INTEGER,          -- expected fact found in the answer (in_scope only)
    refused INTEGER,                 -- the system declined to answer
    unsupported_numbers INTEGER,     -- count of numbers in the answer not found in the context
    latency_s REAL,
    answer TEXT,
    error TEXT
);
"""


def connect(db_path=DB_PATH):
    """Open a connection (creating the file and tables on first use)."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(evaluations)")}
    for column in ("faithfulness", "relevance"):  # added later; older runs keep NULL
        if column not in columns:
            conn.execute(f"ALTER TABLE evaluations ADD COLUMN {column} REAL")
    return conn


def _now():
    return datetime.now().isoformat(timespec="seconds")


def log_interaction(model, question, answer, latency_s, retrieval, scores=None,
                    error=None, mode="chat", comparison_id=None, db_path=DB_PATH):
    """Store one answer and return its id. `retrieval` is a dict with chunks/sources/best_distance."""
    scores = scores or {}
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            """INSERT INTO interactions (created_at, mode, comparison_id, model, question, answer,
                   latency_s, chunks_retrieved, best_distance, sources, faithfulness, relevance,
                   unsupported_numbers, error)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (_now(), mode, comparison_id, model, question, answer, latency_s,
             retrieval.get("count", 0), retrieval.get("best_distance"),
             json.dumps(retrieval.get("sources", [])),
             scores.get("faithfulness"), scores.get("relevance"),
             json.dumps(scores.get("unsupported_numbers", [])), error),
        )
        return cur.lastrowid


def save_feedback(interaction_id, vote, db_path=DB_PATH):
    """Insert or replace the thumbs up/down vote of an interaction."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO feedback VALUES (?,?,?)",
                     (interaction_id, vote, _now()))


def save_rating(interaction_id, relevance, faithfulness, completeness, db_path=DB_PATH):
    """Insert or replace a human 1-5 rating."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO ratings VALUES (?,?,?,?,?)",
                     (interaction_id, relevance, faithfulness, completeness, _now()))


def fetch_all(sql, params=(), db_path=DB_PATH):
    """Run a SELECT and return a list of dicts (used by the monitoring dashboard)."""
    with closing(connect(db_path)) as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def log_evaluation(run_id, config, model, question_id, kind, retrieval_hit, answer_correct, refused,
                   unsupported_numbers, latency_s, answer, error, faithfulness=None, relevance=None, db_path=DB_PATH):
    """Store the outcome of one test question for one model."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute(
            """INSERT INTO evaluations (run_id, created_at, config, model, question_id, kind, retrieval_hit,
                   answer_correct, refused, unsupported_numbers, latency_s, answer, error, faithfulness, relevance)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (run_id, _now(), json.dumps(config), model, question_id, kind, retrieval_hit, answer_correct,
             refused, unsupported_numbers, latency_s, answer, error, faithfulness, relevance))
