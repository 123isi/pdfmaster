from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import sqlite3
from datetime import datetime
import json
import math
from io import BytesIO

import pdfplumber
import requests
from bs4 import BeautifulSoup
import vertexai
from vertexai.generative_models import GenerativeModel


# Vertex AI / Gemini 설정 (환경변수에서 읽음)
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID")
GCP_LOCATION = os.getenv("GCP_LOCATION", "us-central1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

_vertex_model: Optional[GenerativeModel] = None

# --- SQLite Configuration ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "knowledge.db")


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                source TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                embedding TEXT,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _get_conn() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH)


def _chunk_text(text: str, max_chars: int = 800, overlap: int = 200) -> List[str]:
    clean = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in clean.split("\n") if p.strip()]
    chunks: List[str] = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 1 <= max_chars:
            current = (current + "\n" + para).strip()
        else:
            if current:
                chunks.append(current)
            # 길면 그대로 자르기
            while len(para) > max_chars:
                chunks.append(para[:max_chars])
                para = para[max_chars - overlap :]
            current = para

    if current:
        chunks.append(current)

    return chunks


def _get_embedding(text: str) -> Optional[List[float]]:
    """
    현재는 Vertex AI 임베딩 모델을 사용하지 않고,
    키워드 기반 검색만 사용하므로 항상 None을 반환합니다.

    나중에 TextEmbeddingModel 등을 연결하고 싶으면 이 함수만 교체하면 됩니다.
    """
    return None


def _cosine(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


def _extract_text_from_pdf(file: UploadFile) -> str:
    content = file.file.read()
    with pdfplumber.open(BytesIO(content)) as pdf:  # type: ignore[name-defined]
        texts = []
        for page in pdf.pages:
            page_text = page.extract_text() or ""
            texts.append(page_text)
        return "\n".join(texts)


def _extract_text_from_url(url: str) -> str:
    resp = requests.get(url, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    # 스크립트/스타일 제거
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    return text


class UploadPdfResponse(BaseModel):
    document_id: int
    title: str
    chunk_count: int


class UploadUrlRequest(BaseModel):
    url: str
    title: Optional[str] = None


class UploadUrlResponse(BaseModel):
    document_id: int
    title: str
    chunk_count: int


class SourceChunk(BaseModel):
    document_id: int
    title: str
    source: str
    snippet: str


class QueryRequest(BaseModel):
    query: str
    top_k: int = 5


class QueryResponse(BaseModel):
    answer: str
    sources: List[SourceChunk]


app = FastAPI()


@app.on_event("startup")
def on_startup() -> None:
    global _vertex_model
    if GCP_PROJECT_ID and GCP_LOCATION:
        try:
            vertexai.init(project=GCP_PROJECT_ID, location=GCP_LOCATION)
            _vertex_model = GenerativeModel(GEMINI_MODEL)
            print("Vertex AI initialized with model:", GEMINI_MODEL)
        except Exception as exc:
            _vertex_model = None
            print("Vertex AI initialization failed:", repr(exc))
    else:
        print("Vertex AI not configured (GCP_PROJECT_ID or GCP_LOCATION missing)")
    init_db()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _store_document(title: str, source: str, doc_type: str, text: str) -> UploadPdfResponse:
    chunks = _chunk_text(text)

    conn = _get_conn()
    try:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT INTO documents (title, source, doc_type, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (title, source, doc_type, now),
        )
        doc_id = cursor.lastrowid

        for idx, chunk in enumerate(chunks):
            emb = _get_embedding(chunk)
            emb_text = json.dumps(emb) if emb is not None else None
            cursor.execute(
                """
                INSERT INTO chunks (document_id, chunk_index, text, embedding)
                VALUES (?, ?, ?, ?)
                """,
                (doc_id, idx, chunk, emb_text),
            )

        conn.commit()
    finally:
        conn.close()

    return UploadPdfResponse(
        document_id=doc_id,
        title=title,
        chunk_count=len(chunks),
    )


@app.post("/knowledge/upload/pdf", response_model=UploadPdfResponse)
async def upload_pdf(file: UploadFile = File(...)) -> UploadPdfResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="파일 이름이 없습니다.")
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="PDF 파일만 업로드할 수 있습니다.")

    from io import BytesIO  # type: ignore

    text = _extract_text_from_pdf(file)
    if not text.strip():
        raise HTTPException(status_code=400, detail="PDF에서 텍스트를 추출하지 못했습니다.")

    title = file.filename
    return _store_document(title=title, source=file.filename, doc_type="PDF", text=text)


@app.post("/knowledge/upload/url", response_model=UploadUrlResponse)
async def upload_url(body: UploadUrlRequest) -> UploadUrlResponse:
    try:
        text = _extract_text_from_url(body.url)
    except Exception:
        raise HTTPException(status_code=400, detail="URL에서 텍스트를 가져오지 못했습니다.")

    if not text.strip():
        raise HTTPException(status_code=400, detail="URL에서 유의미한 텍스트를 찾지 못했습니다.")

    title = body.title or body.url
    base_resp = _store_document(title=title, source=body.url, doc_type="URL", text=text)
    return UploadUrlResponse(
        document_id=base_resp.document_id,
        title=base_resp.title,
        chunk_count=base_resp.chunk_count,
    )


def _retrieve_chunks(query: str, top_k: int) -> List[Dict[str, Any]]:
    conn = _get_conn()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT c.id, c.document_id, c.text, c.embedding, d.title, d.source
            FROM chunks c
            JOIN documents d ON c.document_id = d.id
            """
        )
        rows = cursor.fetchall()
    finally:
        conn.close()

    if not rows:
        return []

    query_emb = _get_embedding(query)
    scored: List[Dict[str, Any]] = []

    for chunk_id, doc_id, text, emb_text, title, source in rows:
        score = 0.0
        if query_emb is not None and emb_text:
            try:
                emb = json.loads(emb_text)
                score = _cosine(query_emb, emb)
            except Exception:
                score = 0.0
        else:
            # 임시 키워드 기반 점수
            lowered = text.lower()
            score = sum(1.0 for w in query.lower().split() if w in lowered)

        scored.append(
            {
                "chunk_id": chunk_id,
                "document_id": doc_id,
                "text": text,
                "score": score,
                "title": title,
                "source": source,
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def _build_answer(query: str, contexts: List[Dict[str, Any]]) -> str:
    if not contexts:
        return (
            "저장된 문서에서 관련 내용을 찾지 못했습니다. "
            "먼저 PDF나 URL을 업로드한 뒤 다시 질문해 주세요."
        )

    # Vertex AI / Gemini가 설정되지 않은 경우: 검색된 조각만 보여줌
    if _vertex_model is None:
        merged_snippets = []
        for idx, ctx in enumerate(contexts, start=1):
            snippet = ctx["text"].strip().replace("\n", " ")
            if len(snippet) > 300:
                snippet = snippet[:297] + "..."
            merged_snippets.append(f"[{idx}] {snippet}")

        merged = "\n".join(merged_snippets)

        return (
            "외부 LLM 없이, 저장된 문서에서 관련 있는 부분만 모아 보여줍니다.\n\n"
            f"질문: {query}\n\n"
            f"관련 문서 조각들:\n{merged}"
        )

    # 여기서부터는 Vertex AI Gemini로 RAG 답변 생성
    context_blocks = []
    for idx, ctx in enumerate(contexts, start=1):
        context_blocks.append(
            f"[{idx}] (제목: {ctx['title']})\n{ctx['text'][:800]}"
        )
    context_text = "\n\n".join(context_blocks)

    prompt_text = (
        "당신은 사용자의 개인 지식 공간을 도와주는 한국어 AI 튜터입니다.\n"
        "아래 문맥을 최대한 활용하여 질문에 답변해 주세요.\n"
        "질문에 '1번 문제'처럼 번호만 있고 문제 본문이 보이지 않더라도,\n"
        "문맥에서 다루는 개념과 예시를 바탕으로 문제 유형을 추론해 풀이를 시도해 주세요.\n"
        "문맥이 충분하지 않아 추정이 섞인 경우에는, 한 문장으로만 짧게 그 점을 밝혀 주세요.\n"
        "답변에서는 **, ``` 등의 마크다운 문법을 절대 사용하지 말고, 일반 텍스트만 사용해 주세요.\n\n"
        f"질문: {query}\n\n"
        f"문맥:\n{context_text}"
    )

    try:
        response = _vertex_model.generate_content(prompt_text)  # type: ignore[union-attr]
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("Gemini response was empty")
        return text.strip()
    except Exception as exc:
        # 실패 시에도 검색 조각 폴백
        merged_snippets = []
        for idx, ctx in enumerate(contexts, start=1):
            snippet = ctx["text"].strip().replace("\n", " ")
            if len(snippet) > 300:
                snippet = snippet[:297] + "..."
            merged_snippets.append(f"[{idx}] {snippet}")
        merged = "\n".join(merged_snippets)
        return (
            "Gemini 호출에 실패하여, 관련 문서 조각만 보여줍니다.\n\n"
            f"오류: {exc}\n\n"
            f"질문: {query}\n\n"
            f"관련 문서 조각들:\n{merged}"
        )


@app.post("/knowledge/query", response_model=QueryResponse)
async def query_knowledge(body: QueryRequest) -> QueryResponse:
    if not body.query.strip():
        raise HTTPException(status_code=400, detail="질문을 입력해 주세요.")

    contexts = _retrieve_chunks(body.query, body.top_k)
    if not contexts:
        raise HTTPException(status_code=404, detail="저장된 지식이 없습니다. 먼저 PDF나 URL을 업로드해 주세요.")

    answer = _build_answer(body.query, contexts)

    sources: List[SourceChunk] = []
    for ctx in contexts:
        snippet = ctx["text"].strip().replace("\n", " ")
        if len(snippet) > 200:
            snippet = snippet[:197] + "..."
        sources.append(
            SourceChunk(
                document_id=ctx["document_id"],
                title=ctx["title"],
                source=ctx["source"],
                snippet=snippet,
            )
        )

    return QueryResponse(answer=answer, sources=sources)
