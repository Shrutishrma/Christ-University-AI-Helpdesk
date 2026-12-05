# Project guide: what each file does and what happens

## 1. The project in one paragraph

A student asks a question. The app searches official Christ University documents for the most relevant passages, gives only those passages to a language model running on your own computer (through Ollama), and shows the answer with its sources. Every answer is logged so the models can be monitored and compared. This technique is called **RAG** (retrieval-augmented generation).

```
Browser (React)  --HTTP/JSON-->  api.py (FastAPI)  -->  rag.py        --> ChromaDB (document search)
                                                  -->  llm.py        --> Ollama (the models)
                                                  -->  monitoring.py --> database.py --> SQLite (logs)
```

## 2. Frontend files (`frontend/`)

| File | What it does |
|---|---|
| `index.html` | The single web page. Sets the title and tab icon and loads `src/main.jsx`. |
| `src/main.jsx` | Starts React: puts `<App />` on the page and loads the stylesheet. |
| `src/App.jsx` | The frame around every page: side navigation, top bar, model selector, status, warning banners. Holds shared data (current page, model, settings, chat history). |
| `src/api.js` | The only file that talks to the backend. One function per request, with readable error messages. |
| `src/components.jsx` | Reusable pieces: icons, page header, notice, badge, bar, stat card, table, and the source chips with passage cards. |
| `src/interactive.jsx` | Interactivity: theme switch, click ripple, typing effect, count-up numbers and the Ctrl+K command menu. |
| `src/history.js` | Saved chats: keeps up to 30 conversations in the browser's storage; open or delete them from "Recent chats", or with Ctrl+K on phones. |
| `src/styles.css` | The whole look: colour variables for light and dark mode, layout, components and screen-size rules. |
| `src/pages/Chat.jsx` | Greeting, suggestion cards, conversation, loading animation, thumbs up/down and the input box. |
| `src/pages/Compare.jsx` | Sends one question to all three models, shows the answers side by side with automated measurements and 1–5 rating sliders. |
| `src/pages/Evaluation.jsx` | Runs the fixed test questions, shows progress, accuracy per model, findings and per-question pass/fail. |
| `src/pages/Monitoring.jsx` | Dashboard: totals, performance per model, retrieval quality, recent questions and errors. |
| `src/pages/Knowledge.jsx` | Upload, filter, delete and re-scan documents; set how many passages are retrieved and how strict the match is. |
| `vite.config.js` | Development server settings. Forwards `/api` requests to the backend on port 8000. |
| `package.json` | JavaScript dependencies and the `dev`, `build` and `preview` commands. |
| `package-lock.json` | Records exact dependency versions. Generated automatically. |
| `dist/` | The built website that `api.py` serves. Created by `npm run build`; do not edit by hand. |
| `node_modules/` | Downloaded libraries. Do not edit. |

## 3. Backend files (project root)

| File | What it does |
|---|---|
| `api.py` | The web server. Turns the Python modules into HTTP endpoints, runs indexing and evaluation in the background, and serves `frontend/dist`. |
| `rag.py` | Reads PDF, DOCX and TXT files, splits them into passages, converts them to vectors, stores them in ChromaDB and finds the closest passages for a question. |
| `llm.py` | Connects to Ollama. Lists the three models, holds the instructions given to them and turns technical errors into plain messages. |
| `monitoring.py` | Automated answer checks, evaluation runs and the calculations behind the dashboard. |
| `database.py` | Creates and uses the SQLite tables: `interactions`, `feedback`, `ratings`, `evaluations`. |
| `fetch_knowledge.py` | Downloads official university pages and PDFs into the knowledge base. Needs internet. |
| `tests.py` | Backend tests that work without Ollama. |
| `setup.ps1` | One-time setup: Python environment, packages, frontend build and model downloads. |
| `run.ps1` | Starts the app and opens http://localhost:8000. |
| `requirements.txt` | Python dependencies. |
| `README.md` | Installation, architecture, evaluation results and troubleshooting. |

## 4. Data (`data/`)

| Item | What it holds |
|---|---|
| `knowledge_base/` | The source documents the assistant may answer from. |
| `eval_questions.json` | Test questions with their expected answers. |
| `chroma/` | The search index of document passages. Created automatically. |
| `helpdesk.db` | Logs, votes, ratings and evaluation results. Created automatically. |

## 5. What happens, step by step

### When the app starts
1. `run.ps1` starts the server (`api.py`) and opens the browser.
2. `App.jsx` calls `GET /api/status` to find out which models are installed and how many documents are indexed.
3. If Ollama is running, new or changed documents are indexed in the background. A moving line under the top bar shows this.
4. The status is checked again every 20 seconds, or every 4 seconds while indexing.

### When a student asks a question
1. `Chat.jsx` shows the question and calls `POST /api/chat` through `api.js`.
2. `rag.py` finds the closest passages (4 by default) and drops any that are too far from the question (distance above 0.75).
3. If nothing is left, the app replies that the information is not available, **without asking the model**.
4. Otherwise `llm.py` sends the passages and the question to the selected model.
5. `monitoring.py` scores the answer and `database.py` saves it.
6. The browser shows the answer, its sources and the thumbs buttons.

### The other pages

| Action | Request | Result |
|---|---|---|
| Compare models | `POST /api/compare` | Same passages go to all three models. |
| Thumbs up or down | `POST /api/feedback` | Vote is saved. |
| Save a rating | `POST /api/rating` | Human 1–5 scores are saved. |
| Run evaluation | `POST /api/evaluation/run`, then `GET /api/evaluation/progress` | Test questions run in the background; progress is checked every 2 seconds. |
| Open Evaluation | `GET /api/evaluation` | Stored runs and findings. |
| Open Monitoring | `GET /api/monitoring` | Dashboard figures. |
| Manage documents | `GET`, `POST`, `DELETE /api/documents`, `POST /api/documents/rescan` | List, upload, delete or re-index files. |

## 6. The redesign (December 2026)

The interface follows the style of Google's **Material Design 3**. It keeps Christ University branding and uses no Google logo or name. It is written with the project's own React components and CSS, not the official Material component library. No new libraries were added, and the backend code is unchanged.

| Area | Before | After |
|---|---|---|
| Navigation | Fixed sidebar; pop-out menu on phones | Collapsible side navigation; bottom bar on phones |
| Model and status | In the sidebar | In the top bar |
| Missing-model command | In the sidebar | Banner under the top bar |
| Chat | Plain welcome and buttons | Greeting, topic cards, rounded input that grows with the text |
| Answers | Plain text | Assistant icon, loading shimmer, numbered passage cards |
| Look | Bordered boxes, one dark blue | Tonal surfaces, rounded shapes, light and dark colours |

**Files changed:** `App.jsx`, `Chat.jsx` and `styles.css` (rewritten); `components.jsx` (three new icons, new source cards); `index.html` (icon colour); `README.md` (one troubleshooting line). `dist/` was rebuilt.

**Fonts:** Google Sans or Roboto is used if installed on the visitor's computer, otherwise Segoe UI or the system font. Nothing is downloaded from the internet.

**Previous version:** saved in `frontend_backup/` (source, built site, `index.html` and `package.json`). To go back, copy its contents over `frontend/`. Delete the folder once you no longer need it.

**Interactive features (added afterwards):**

| Feature | How to use it |
|---|---|
| Light/dark theme | Sun or moon button in the top bar; the choice is remembered |
| Command menu | Ctrl+K or the search button; jump to a page, or type a question and ask it |
| Jump to the question box | Press `/` on the Chat page |
| Topic filter | Buttons above the suggestion cards |
| Typing effect | New answers appear word by word; click to show all |
| Copy, ask again | Buttons under each answer |
| Stop waiting | The send button becomes a stop button. The server still finishes and logs that answer |
| Sortable tables | Click a column heading marked with arrows |
| Animations | Click ripple, page entrance, hover lift, counting numbers, growing bars; reduced when the system asks for less motion |

These were tested in headless Edge at desktop and phone width with sample answers (theme, filter, typing, copy, ask again, stop, command menu, sorting), with no script errors.

## 7. How the redesign was checked

| Check | Result |
|---|---|
| `npm run build` | Succeeded |
| `tests.py` (backend) | All passed |
| Headless Microsoft Edge: desktop light, desktop dark and phone width | All five pages opened with no script errors and no sideways page overflow |
| Chat, passages, thumbs, new chat, collapsed navigation, comparison, rating | Worked, using sample answers in place of a real model |
| Bar chart colour against the light and dark backgrounds | Passed contrast check |

**Not checked:** real model answers (Ollama was not running), file upload and delete, a live evaluation run, and browsers other than Edge.

## 8. Run it

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

After editing anything in `frontend/src`, rebuild so the change appears:

```powershell
cd frontend
npm run build
```
