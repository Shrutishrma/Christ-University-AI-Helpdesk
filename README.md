# Christ University Student Helpdesk: RAG + three local LLMs + PEFT (LoRA) + LLMOps

A helpdesk chatbot that answers **only from official Christ University documents**. Embeddings, retrieval and all three language models run locally through Ollama; nothing is sent to an external AI service.

## Project structure

```
Christ_University_AI_Helpdesk/
├── api.py               FastAPI backend: HTTP endpoints over the modules below (and serves the built React app)
├── frontend/            React + Vite interface (Chat, Compare models, Evaluation, Monitoring, Knowledge base)
│   └── src/             App.jsx (shell), pages/*.jsx, components.jsx, api.js, styles.css
├── rag.py               load PDF/DOCX/TXT -> chunk -> embed -> ChromaDB -> retrieve
├── llm.py               Ollama: the 3 chat models + embedding model, prompt, friendly errors
├── monitoring.py        automated answer checks, evaluation runs, dashboard queries
├── database.py          SQLite: interactions, feedback, human ratings, evaluations
├── fetch_knowledge.py   downloads the official pages/PDFs into the knowledge base (run once)
├── tests.py             tests that need no Ollama
├── hf_runtime.py        Gemma 3 1B through Hugging Face, with and without the LoRA adapter
├── finetune/            dataset builder, training script, data, trained adapter, measured results
├── requirements-peft.txt
├── setup.ps1, run.ps1, requirements.txt, README.md
└── data/
    ├── knowledge_base/  the documents (24 official files from christuniversity.in)
    ├── eval_questions.json   fixed test set with known answers (used by the Evaluation page)
    ├── chroma/ , helpdesk.db  created automatically (vector index, logs)
```

## Install and run (PowerShell)

1. Python 3.10-3.13 from https://www.python.org/downloads/ (tick *py launcher*). Check: `py --version`
2. Node.js LTS from https://nodejs.org (builds the React interface). Check: `node --version`
3. Ollama from https://ollama.com/download/windows. Check: `ollama --version`
4. In this folder:
```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1     # venv, Python packages, React build, model downloads (~5 GB)
.\.venv\Scripts\python.exe fetch_knowledge.py            # only if data\knowledge_base is empty / to refresh it
powershell -ExecutionPolicy Bypass -File .\run.ps1       # opens http://localhost:8000
```
Development with live reload: run `.\.venv\Scripts\python.exe -m uvicorn api:app --reload` in one terminal and `npm run dev` inside `frontend\` in another, then open http://localhost:5173.
Models by hand: `ollama pull embeddinggemma`, `ollama pull llama3.2:3b`, `ollama pull qwen2.5:3b`, `ollama pull gemma3:1b`.
The first start indexes the knowledge base (about 6 minutes on a CPU); later starts are instant because only new or changed files are indexed.

## Architecture

```
React (Vite)  --HTTP/JSON-->  FastAPI (api.py)  -->  rag.py / llm.py / monitoring.py / database.py
                                                      |             |
                                                 ChromaDB       Ollama (3 LLMs + EmbeddingGemma)   SQLite (LLMOps logs)
```
The browser only shows data. Retrieval, generation, scoring and logging all happen in the Python modules, so the
same code can be tested without the interface (`tests.py`). Long jobs (indexing, evaluation) run in background
threads; the interface polls their progress.

## How it works

1. **Load and chunk** – PDF (page by page, so answers can cite page numbers), DOCX or TXT is split into passages of about 800 characters, cut at sentence/word ends with a 150-character overlap.
2. **Embed and store** – EmbeddingGemma turns each passage into a vector, stored in ChromaDB (cosine distance).
3. **Retrieve** – the question is embedded and the 4 nearest passages are taken; passages with distance above 0.75 are dropped. If none remain, the app says the information is not available **without calling the LLM**, so it cannot guess.
4. **Generate** – the selected model gets a strict prompt (use only this context, never invent fees, dates, rules or links) at temperature 0.1.
5. **Show and log** – the answer, model, time, sources (document and page) and 👍/👎 are shown; everything is logged to SQLite.

**Adding documents** (Knowledge base page, drag and drop) lets you put new material, such as a fresh circular, into the knowledge base. It is chunked, embedded and searchable immediately, and is cited like any other source. Delete files you do not want used on the Knowledge base page.

## LLMOps in this project

| Practice | Where |
|---|---|
| Query, response, model, latency, retrieval and error logging | `interactions` table, Monitoring page |
| User feedback and human 1-5 ratings | 👍/👎 in chat; rating sliders on Compare models |
| Live monitoring dashboard (latency, votes, retrieval quality, errors) | Monitoring page |
| Automated evaluation on a fixed test set, stored with its settings (top-k, distance threshold, chunk size, embedding model) | Evaluation page, `evaluations` table |
| Same-context model comparison | Compare models page |
| Index versioning: changing chunk settings or loading code re-indexes automatically | `rag.py` fingerprint |

Automated scores are separated from human judgement everywhere in the interface.

## PEFT: LoRA fine-tuning of Gemma 3 1B

LoRA was trained on a laptop CPU (Intel i5-1235U, 15.7 GB RAM). QLoRA was **not** run: there is no CUDA GPU. Ollama's quantized models are not QLoRA.

| Setting | Value |
|---|---|
| Base model | `unsloth/gemma-3-1b-it` (public copy of Gemma 3 1B; Gemma terms of use apply) |
| LoRA rank / alpha / dropout | 8 / 16 / 0.05 |
| Target modules | q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj |
| Trainable parameters | 6,522,880 of 1,006,408,832 (0.648%) |
| Learning rate, batch, accumulation | 2e-4, 1, 4 |
| Data | 75 training and 8 validation examples |
| Epochs completed | **2 of 3** (the run was interrupted; the epoch 2 adapter is used) |
| Training time | about 73 minutes, 38 optimizer steps |
| Validation loss | 2.61 before, 0.74 after epoch 1, 0.86 after epoch 2 |

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-peft.txt
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('unsloth/gemma-3-1b-it', allow_patterns=['*.json','*.safetensors','*.model','*.jinja','*.md'])"
.\.venv\Scripts\python.exe finetune\train_lora.py      # optional: retrain (the trained adapter is included)
```
The adapter is used in the hybrid RAG pipeline by choosing **Gemma 3 1B HF + LoRA** in the model list. The PEFT Lab page shows the training record and runs the before/after comparison.

## Evaluation results (CPU only)

### Three Ollama models (run `33c3221a`, 37 questions: 31 in-scope, 6 out-of-scope)

| Model | Answer accuracy | Retrieval hit | Correct refusals | Median time | Faithfulness | Relevance |
|---|---|---|---|---|---|---|
| Llama 3.2 (3B) | 29/31 (94%) | 100% | 6/6 | 33.2 s | 0.96 | 0.58 |
| Qwen 2.5 (3B) | 27/31 (87%) | 100% | 6/6 | 32.8 s | 0.95 | 0.67 |
| Gemma 3 (1B) | 24/31 (77%) | 100% | 6/6 | 17.6 s | 0.90 | 0.71 |

Medians are shown because the laptop slept during one Qwen answer. Qwen's answer to Q15 was correct but marked wrong because "09:00 pm" was missing from the accepted spellings (added afterwards; the stored result is unchanged).

### Before and after PEFT (run `2ac070f7`, first 15 questions only: 13 in-scope, 2 out-of-scope)

| Measure | Before | After LoRA |
|---|---|---|
| Answer accuracy | 13/13 (100%) | 11/13 (85%) |
| Correct refusals | 2/2 | 2/2 |
| Faithfulness (word overlap) | 0.90 | 0.96 |
| Relevance | 0.63 | 0.61 |
| Numbers not in context | 0 | 1 |
| Median time | 27.1 s | 27.0 s |

The full 37-question comparison was not completed in time. Both refusals happened because retrieval found nothing, so they do not test the adapter. The result database (`data/helpdesk.db`) is not in this repository; re-run the evaluations to reproduce them.

## Interpretation and recommendations

* **Llama 3.2 3B** was the most accurate on the 37 questions; use it when accuracy matters most.
* **Gemma 3 1B** was about twice as fast; use it when speed matters on a modest machine.
* **This LoRA adapter did not improve accuracy** (it broke Q8 and Q15) and should not replace the base model. Likely causes, not proven: a very small training set and mild overfitting (validation loss rose in epoch 2). More varied data and a full re-evaluation are needed.
* **Retrieval plus a strict "not found" fallback** refused every out-of-scope question in the three-model run, and the interface always shows source passages for checking.

## Limitations

* Small test sets; differences of one or two questions are noise. The judge is a text match.
* Some training passages come from the same documents as the evaluation questions (the questions themselves are not in the training data).
* The Hugging Face runtime (PEFT) and Ollama's quantized models are not directly comparable on speed.
* The knowledge base is a snapshot of public christuniversity.in pages and PDFs taken on 18 Nov 2026. No OCR; each question is answered independently.

## Tests

```powershell
.\.venv\Scripts\python.exe tests.py
```
Covers TXT/DOCX/PDF loading, chunking, indexing and retrieval (with fake embeddings, so no Ollama needed), SQLite logging, automated scoring, evaluation judging, Ollama-unavailable handling and the API's validation and error responses. The interface itself was checked by hand in a browser (chat, sources, thumbs, upload/delete, three-model comparison, evaluation, monitoring, mobile width); there are no automated UI tests.

## Troubleshooting

* **`python` not found:** the scripts use `py`; install Python as above.
* **`ollama pull` fails with `x509: certificate signed by unknown authority`:** your network or antivirus (for example Sophos) inspects HTTPS with its own certificate. Do not disable verification; ask IT to trust that certificate or exclude `registry.ollama.ai` and `*.r2.cloudflarestorage.com`, or download on another network. Downloads resume where they stopped.
* **Ollama not running:** start the Ollama app or run `ollama serve`; the app shows a status instead of crashing.
* **Model "not installed":** a banner under the top bar shows the exact `ollama pull` command.
* **Blank page or "Cannot reach the helpdesk server":** start the app with `run.ps1` (the backend must be running); if `frontend\dist` is missing, run `npm install` and `npm run build` inside `frontend\`.
* **Too many "not found" answers:** raise *Maximum distance* on the Knowledge base page.
