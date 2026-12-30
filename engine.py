import re, sqlite3, json
from pathlib import Path
import fitz, faiss, numpy as np, requests
from rank_bm25 import BM25Okapi

DATA = Path("data"); FILES = DATA / "files"; FILES.mkdir(parents=True, exist_ok=True)
OLLAMA_MODEL = "llama3.2:3b"
MIN_SIMILARITY = 0.10  # tune this with your test questions
NOT_FOUND = "I could not find this in your documents."

def db():
    con = sqlite3.connect(DATA / "pagzo2.db")
    con.execute("CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, file TEXT, page INT, text TEXT, vec BLOB)")
    con.execute("CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, q TEXT, a TEXT, sources TEXT)")
    return con

_model = None
def embed(texts):
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    return np.asarray(_model.encode(texts, normalize_embeddings=True), dtype="float32")

def split(text, size=180, overlap=40):
    words = text.split()
    for i in range(0, len(words), size - overlap):
        yield " ".join(words[i:i + size])
        if i + size >= len(words):
            break

def page_text(page):
    text = page.get_text()
    if text.strip() or not page.get_images():
        return text
    try:  # scanned page: needs Tesseract with eng, hin and mar data
        return page.get_textpage_ocr(language="eng+hin+mar", dpi=200, full=True).extractText()
    except Exception:
        raise ValueError("This is a scanned PDF. Install Tesseract OCR with English, Hindi and Marathi.")

def ingest(path):
    path = Path(path)
    if path.suffix.lower() == ".docx":
        from docx import Document
        d = Document(path)
        text = [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
        pages = ["\n".join(text)]  # Word files have no fixed pages
    else:
        with fitz.open(path) as pdf:
            pages = [page_text(p) for p in pdf]
    rows = [(path.name, n, c) for n, t in enumerate(pages, 1) for c in split(t)]
    if not rows:
        raise ValueError("No text found in this file.")
    vecs = embed([r[2] for r in rows])
    con = db()
    with con:
        con.execute("DELETE FROM chunks WHERE file=?", (path.name,))
        con.executemany("INSERT INTO chunks(file,page,text,vec) VALUES(?,?,?,?)",
                        [(*r, v.tobytes()) for r, v in zip(rows, vecs)])
    con.close()
    return len(rows)

STOP = set("a an and are as at be by do does for from how i in is it my of on or the this to was what when where which who with".split())

def tokens(s):
    return [w for w in re.findall(r"[\w\u0900-\u097F]+", s.lower()) if w not in STOP]

def search(query, k=5, mode="hybrid", file=None):
    con = db()
    rows = con.execute("SELECT file,page,text,vec FROM chunks WHERE ? IS NULL OR file=?", (file, file)).fetchall()
    con.close()
    if not rows:
        return [], 0.0
    vecs = np.vstack([np.frombuffer(r[3], dtype="float32") for r in rows])
    index = faiss.IndexFlatIP(vecs.shape[1]); index.add(vecs)
    sims, ids = index.search(embed([query]), min(20, len(rows)))
    scores = BM25Okapi([tokens(r[2]) for r in rows]).get_scores(tokens(query))
    words = set(tokens(query))
    keyword = [i for i in np.argsort(scores)[::-1][:20] if words & set(tokens(rows[i][2]))]
    lists = {"keyword": [keyword], "meaning": [ids[0]], "hybrid": [keyword, ids[0]]}[mode]
    fused = {}
    for ranked in lists:  # reciprocal rank fusion
        for rank, i in enumerate(ranked):
            fused[int(i)] = fused.get(int(i), 0) + 1 / (60 + rank + 1)
    top = sorted(fused, key=fused.get, reverse=True)[:k]
    return [{"file": rows[i][0], "page": rows[i][1], "text": rows[i][2]} for i in top], float(sims[0][0])

def llm(prompt, limit=350):
    r = requests.post("http://localhost:11434/api/generate", stream=True, timeout=300,
                      json={"model": OLLAMA_MODEL, "prompt": prompt, "keep_alive": "30m",
                            "options": {"temperature": 0, "num_predict": limit, "num_ctx": 4096}})
    r.raise_for_status()
    for line in r.iter_lines():
        if line:
            yield json.loads(line).get("response", "")

def summarise(file):
    con = db()
    texts = [r[0] for r in con.execute("SELECT text FROM chunks WHERE file=? ORDER BY id", (file,))]
    con.close()
    while len(texts) > 6:  # summarise in groups until it fits
        yield {"status": f"Reading the whole document, {len(texts)} parts left"}
        texts = ["".join(llm("Summarise in 80 words:\n" + "\n".join(texts[i:i+6]), 160))
                 for i in range(0, len(texts), 6)]
    for t in llm("Summarise this document clearly in its main points:\n" + "\n".join(texts), 450):
        yield {"token": t}

def answer(question, file=None, previous=None):
    """Yields {"sources"}, {"status"} and {"token"} events."""
    try:
        if re.search(r"summar|what is (this|the) .*about", question.lower()):
            if not file:
                yield {"token": "Choose one document in the list next to the question box, then ask again."}
                return
            yield from summarise(file)
            return
        hits, best = search(f"{previous['q']} {question}" if previous else question, k=3, file=file)
        if not hits or best < MIN_SIMILARITY:
            yield {"token": NOT_FOUND}
            return
        context = "\n\n".join(f"[{n}] {h['text']}" for n, h in enumerate(hits, 1))
        history = f"Previous question: {previous['q']}\nPrevious answer: {previous['a'][:600]}\n\n" if previous else ""
        yield {"sources": hits}
        for t in llm(f"Answer the question using only the passages, in the language of the question. "
                     f"Cite like [1]. If no passage has the answer, say '{NOT_FOUND}'\n\n"
                     f"Passages:\n{context}\n\n{history}Question: {question}\nAnswer:"):
            yield {"token": t}
    except requests.RequestException:
        yield {"token": "The local model is not reachable. Start Ollama and try again."}

embed(["warm up"])
