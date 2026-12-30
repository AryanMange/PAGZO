from pathlib import Path
from fastapi import FastAPI, UploadFile, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
import json, io
from pydantic import BaseModel
import requests
import engine

app = FastAPI(title="Pagzo")
app.mount("/files", StaticFiles(directory=engine.FILES), name="files")

class Question(BaseModel):
    question: str
    chat: str
    file: str | None = None

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.post("/upload")
def upload(file: UploadFile):
    name = Path(file.filename).name
    if not name.lower().endswith((".pdf", ".docx")):
        raise HTTPException(400, "Choose a PDF or Word (.docx) file.")
    path = engine.FILES / name
    path.write_bytes(file.file.read())
    try:
        return {"file": name, "passages": engine.ingest(path)}
    except Exception as e:
        path.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not read this file. {e}")

@app.post("/ask")
def ask(q: Question):
    con = engine.db()
    last = con.execute("SELECT q, a FROM chats WHERE chat=? ORDER BY id DESC LIMIT 1", (q.chat,)).fetchone()
    con.close()
    previous = {"q": last[0], "a": last[1]} if last else None

    def stream():
        text, sources = "", []
        for event in engine.answer(q.question, q.file, previous):
            text += event.get("token", "")
            sources = event.get("sources", sources)
            yield json.dumps(event) + "\n"
        con = engine.db()
        with con:
            con.execute("INSERT INTO chats(chat,q,a,sources) VALUES(?,?,?,?)", (q.chat, q.question, text, json.dumps(sources)))
        con.close()
    return StreamingResponse(stream(), media_type="application/x-ndjson")

con = engine.db()  # add the chat column to older databases
if "chat" not in [c[1] for c in con.execute("PRAGMA table_info(chats)")]:
    with con:
        con.execute("ALTER TABLE chats ADD COLUMN chat TEXT DEFAULT 'earlier'")
con.close()

@app.get("/chats")
def chats():
    con = engine.db()
    rows = con.execute("SELECT c.chat, (SELECT q FROM chats WHERE chat=c.chat ORDER BY id LIMIT 1) FROM chats c GROUP BY c.chat ORDER BY MAX(c.id) DESC").fetchall()
    con.close()
    return [{"id": r[0], "title": r[1]} for r in rows]

@app.get("/chats/{chat}")
def history(chat: str):
    con = engine.db()
    rows = con.execute("SELECT q, a, sources FROM chats WHERE chat=? ORDER BY id", (chat,)).fetchall()
    con.close()
    return [{"q": q, "a": a, "sources": json.loads(s)} for q, a, s in rows]

@app.delete("/chats/{chat}")
def delete_chat(chat: str):
    con = engine.db()
    with con:
        con.execute("DELETE FROM chats WHERE chat=?", (chat,))
    con.close()
    return {}

@app.get("/documents")
def documents():
    con = engine.db()
    rows = con.execute("SELECT file, COUNT(DISTINCT page), COUNT(*) FROM chunks GROUP BY file ORDER BY file").fetchall()
    con.close()
    return [{"file": f, "pages": p, "passages": n} for f, p, n in rows]

@app.delete("/documents/{name}")
def remove(name: str):
    name = Path(name).name
    con = engine.db()
    with con:
        con.execute("DELETE FROM chunks WHERE file=?", (name,))
    con.close()
    (engine.FILES / name).unlink(missing_ok=True)
    return {"removed": name}

@app.get("/status")
def status():
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=2)
        ready = any(m["name"] == engine.OLLAMA_MODEL for m in r.json()["models"])
    except requests.RequestException:
        ready = False
    return {"model": engine.OLLAMA_MODEL, "ready": ready}

whisper = None

@app.post("/transcribe")
def transcribe(audio: UploadFile):
    global whisper
    try:
        if whisper is None:
            from faster_whisper import WhisperModel
            whisper = WhisperModel("small", device="cpu", compute_type="int8")
        segments, _ = whisper.transcribe(io.BytesIO(audio.file.read()), vad_filter=True,
                                         language="en", beam_size=5,
                                         initial_prompt="Pagzo, ApnaScheme, PDF, resume, research paper.")
        return {"text": " ".join(x.text.strip() for x in segments)}
    except Exception as e:
        raise HTTPException(500, f"Could not transcribe. {e}")
