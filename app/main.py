from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader

from app.llm import analyze_business_report, answer_question
from app.retrieval import chunk_text, retrieve_chunks
from app import state

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
def home():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.post("/analyze")
def analyze(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    try:
        reader = PdfReader(file.file)
        if reader.is_encrypted:
            raise HTTPException(status_code=400, detail="Password-protected PDFs are not supported.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="The uploaded PDF could not be read.") from exc

    if not text:
        raise HTTPException(status_code=400, detail="No readable text was found in the PDF.")

    state.DOCUMENT_CONTEXT = text
    state.DOCUMENT_CHUNKS = chunk_text(text)
    state.CONVERSATION_HISTORY.clear()

    analysis = analyze_business_report(text)
    return analysis


@app.post("/ask")
def ask(question: str):
    if not state.DOCUMENT_CONTEXT:
        return {"answer": "Please upload a report first."}

    context = retrieve_chunks(state.DOCUMENT_CHUNKS, question)
    answer = answer_question(
        context or state.DOCUMENT_CONTEXT[:4000],
        question,
        state.CONVERSATION_HISTORY,
    )
    state.CONVERSATION_HISTORY.extend([
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ])
    del state.CONVERSATION_HISTORY[:-12]
    return {"answer": answer}
