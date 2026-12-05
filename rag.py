"""rag.py - the RAG pipeline: load -> chunk -> embed -> store in ChromaDB -> retrieve."""
import re
import threading
from pathlib import Path

import chromadb
from chromadb.config import Settings
from docx import Document
from pypdf import PdfReader

import llm

BASE_DIR = Path(__file__).parent
KNOWLEDGE_DIR = BASE_DIR / "data" / "knowledge_base"
VECTOR_DIR = BASE_DIR / "data" / "chroma"
SUPPORTED = {".pdf", ".docx", ".txt"}

CHUNK_SIZE = 800        # characters per chunk
CHUNK_OVERLAP = 150     # characters repeated between neighbouring chunks so sentences are not cut off
DEFAULT_TOP_K = 4
EMBED_BATCH = 16        # chunks per embedding request (a whole big PDF in one request times out on CPU)
# Cosine distance above which a chunk is considered irrelevant (0 = identical, 1 = unrelated).
# Measured with EmbeddingGemma on the Christ documents: relevant chunks 0.4-0.7, unrelated 0.9+.
DEFAULT_MAX_DISTANCE = 0.75
ACRONYMS = {"mba", "phd", "ug", "pg", "cpcg", "nep", "it", "ict"}
INDEX_VERSION = 5       # bump when loading/chunking logic changes, so old indexes are rebuilt


# ---------- 1. Load documents ----------
def _join_broken_lines(text):
    """Clean PDF text: private-use bullet glyphs become '•'; one-word-per-line PDFs are joined into sentences."""
    text = re.sub(r"[\ue000-\uf8ff]", "•", text)  # PDF private-use bullet glyphs
    lines = [line for line in text.split("\n") if line.strip()]
    if lines and sum(len(line) for line in lines) / len(lines) < 25:
        return re.sub(r"\s*\n\s*", " ", text)
    return text


def extract_pages(path):
    """Return [(page_number, text)] for a file. Only PDFs have real page numbers (others use page 0)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages = [(number, _join_broken_lines(page.extract_text() or ""))
                 for number, page in enumerate(PdfReader(path).pages, start=1)]
        return [(number, text) for number, text in pages if text.strip()]
    if suffix == ".docx":
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs]
        for table in doc.tables:  # fee structures etc. are often in tables
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        return [(0, "\n\n".join(parts))]
    if suffix == ".txt":
        return [(0, path.read_text(encoding="utf-8", errors="replace"))]
    raise ValueError(f"Unsupported file type: {suffix}")


def extract_text(path):
    """Plain text of the whole file (all pages joined)."""
    return "\n\n".join(text for _, text in extract_pages(path))


def display_name(source):
    """'christ_student_handbook_2026.pdf' -> 'Student Handbook 2026' (for the interface)."""
    stem = Path(source).stem
    stem = re.sub(r"^christ_", "", stem, flags=re.I)
    words = stem.replace("_", " ").split()
    return " ".join(w.upper() if w.lower() in ACRONYMS else w.capitalize() for w in words)


# ---------- 2. Chunking ----------
def _cut_long_paragraph(paragraph, size, overlap):
    """Cut a long paragraph into windows of about `size` characters, preferring sentence or word ends."""
    pieces = []
    while len(paragraph) > size:
        cut = paragraph.rfind(". ", size // 2, size) + 1  # 0 if not found
        if cut <= 0:
            cut = paragraph.rfind(" ", size // 2, size)
        if cut <= 0:
            cut = size
        pieces.append(paragraph[:cut].strip())
        paragraph = _start_at_word(paragraph[max(cut - overlap, 0):])
    if paragraph.strip():
        pieces.append(paragraph.strip())
    return pieces


def _start_at_word(text):
    """Drop a partial first word so overlaps never begin in the middle of a word."""
    first_space = text.find(" ")
    return text[first_space + 1:] if 0 < first_space < 25 else text


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Pack whole paragraphs into chunks of about `size` characters.

    Paragraphs longer than `size` are cut at sentence/word ends. Each new chunk starts with the
    last `overlap` characters of the previous one so that facts on a boundary are not lost.
    """
    paragraphs = [p.strip() for p in text.replace("\r", "").split("\n\n") if p.strip()]
    pieces = []  # (text, already_overlaps_previous): pieces cut from a long paragraph carry their own overlap
    for paragraph in paragraphs:
        if len(paragraph) <= size:
            pieces.append((paragraph, False))
        else:
            pieces.extend((cut, True) for cut in _cut_long_paragraph(paragraph, size, overlap))

    chunks, current = [], ""
    for piece, has_overlap in pieces:
        if current and len(current) + len(piece) + 2 > size:
            chunks.append(current)
            # add the overlap only if the piece does not already contain it (avoids duplicated sentences)
            current = piece if has_overlap else _start_at_word(current[-overlap:]) + "\n\n" + piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current.strip():
        chunks.append(current)
    return chunks


# ---------- 3. Vector store ----------
_clients = {}
_clients_lock = threading.Lock()


def get_collection(path=VECTOR_DIR):
    """Open (or create) the persistent ChromaDB collection that uses cosine distance.

    The client is created once per folder, under a lock: the web server uses several threads.
    """
    with _clients_lock:
        if str(path) not in _clients:
            _clients[str(path)] = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
        client = _clients[str(path)]
    return client.get_or_create_collection("christ_helpdesk", metadata={"hnsw:space": "cosine"})


def _fingerprint(path):
    """Changes when the file changes OR the chunking settings change, which triggers re-indexing."""
    stat = Path(path).stat()
    return f"{stat.st_size}-{stat.st_mtime_ns}-{CHUNK_SIZE}-{CHUNK_OVERLAP}-v{INDEX_VERSION}"


def index_file(path, collection=None):
    """Extract, chunk, embed and store one document. Returns the number of chunks stored."""
    collection = collection or get_collection()
    path = Path(path)
    records = [(page, chunk) for page, text in extract_pages(path) for chunk in chunk_text(text)]
    collection.delete(where={"source": path.name})  # re-indexing replaces the old version
    if not records:
        return 0
    # EmbeddingGemma works best with this document format (see its model card).
    texts = [f"title: {display_name(path.name)} | text: {chunk}" for _, chunk in records]
    embeddings = []
    for start in range(0, len(texts), EMBED_BATCH):
        embeddings.extend(llm.embed(texts[start:start + EMBED_BATCH]))
    collection.add(
        ids=[f"{path.name}::{i}" for i in range(len(records))],
        documents=[chunk for _, chunk in records],
        embeddings=embeddings,
        metadatas=[{"source": path.name, "page": page, "chunk": i, "fingerprint": _fingerprint(path)}
                   for i, (page, _) in enumerate(records)],
    )
    return len(records)


def sync_knowledge_base(collection=None, folder=KNOWLEDGE_DIR):
    """Index every new or changed file in the knowledge-base folder.

    Returns (indexed_files, errors) where errors maps file name -> message.
    """
    collection = collection or get_collection()
    known = {m["source"]: m["fingerprint"] for m in collection.get(include=["metadatas"])["metadatas"]}
    indexed, errors = [], {}
    for path in sorted(Path(folder).glob("*")):
        if path.suffix.lower() not in SUPPORTED or known.get(path.name) == _fingerprint(path):
            continue
        try:
            index_file(path, collection)
            indexed.append(path.name)
        except Exception as exc:  # one bad file must not stop the others
            errors[path.name] = llm.friendly_error(exc, llm.EMBEDDING_MODEL)
    return indexed, errors


def list_documents(collection=None):
    """Return {file name: number of chunks} for everything in the knowledge base."""
    collection = collection or get_collection()
    counts = {}
    for meta in collection.get(include=["metadatas"])["metadatas"]:
        counts[meta["source"]] = counts.get(meta["source"], 0) + 1
    return counts


def delete_document(name, collection=None, folder=KNOWLEDGE_DIR):
    """Remove a document from the vector store and from the knowledge-base folder."""
    (collection or get_collection()).delete(where={"source": name})
    (Path(folder) / name).unlink(missing_ok=True)


# ---------- 4. Retrieval ----------
def retrieve(question, top_k=DEFAULT_TOP_K, max_distance=DEFAULT_MAX_DISTANCE, collection=None):
    """Find the chunks most similar to the question, dropping those that are too distant.

    Returns {'chunks': [{text, source, page, distance}], 'count', 'sources', 'best_distance'}.
    """
    collection = collection or get_collection()
    if collection.count() == 0:
        raise LookupError("The knowledge base is empty. Upload documents in the sidebar, or make sure the "
                          "embedding model is installed (ollama pull embeddinggemma) and re-scan the folder.")
    query_embedding = llm.embed([f"task: search result | query: {question}"])
    result = collection.query(query_embeddings=query_embedding,
                              n_results=min(top_k, collection.count()),
                              include=["documents", "metadatas", "distances"])
    chunks = [
        {"text": text, "source": meta["source"], "page": meta.get("page", 0), "distance": round(dist, 4)}
        for text, meta, dist in zip(result["documents"][0], result["metadatas"][0], result["distances"][0])
        if dist <= max_distance  # relevance filter: avoids feeding unrelated text to the LLM
    ]
    return {
        "chunks": chunks,
        "count": len(chunks),
        "sources": sorted({c["source"] for c in chunks}),
        "best_distance": chunks[0]["distance"] if chunks else round(result["distances"][0][0], 4),
    }
