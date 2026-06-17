# CiteScope RAG Assistant

Built a citation-grounded RAG assistant with document ingestion, vector retrieval, reranking, hallucination evaluation, and FastAPI deployment.

This repository now supports two usage modes:

- Resume-focused mode: FastAPI + Qdrant + Streamlit + OpenAI-compatible models
- Local-first mode: FastAPI + Chroma + deterministic local embeddings/answering for zero-key development

The project remains fully runnable locally while covering the higher-signal engineering pieces you would want on an ML or LLM engineer resume: ingestion, chunk metadata preservation, vector search, reranking, grounded answer generation, evaluation, Dockerization, and tests.

## Resume Bullet

Built a citation-grounded RAG assistant using FastAPI, OpenAI embeddings, Qdrant vector search, reranking, and Ragas-style evaluation to answer questions over PDFs and web pages with source-level citations.

## Architecture Diagram

```text
User
 ├─ Next.js UI (existing local UI)
 └─ Streamlit demo UI
        |
        v
     FastAPI
        |
        ├─ PDF parser (PyMuPDF)
        ├─ Web parser (httpx + BeautifulSoup)
        ├─ Chunker with page-aware metadata
        ├─ Embedding service
        ├─ Vector store abstraction
        │    ├─ Qdrant (resume/demo mode)
        │    └─ Chroma (local fallback)
        ├─ Reranker
        ├─ Grounded answer service
        └─ Evaluation service
```

## Features

- PDF ingestion with preserved page numbers
- Web page ingestion with readable body extraction
- Configurable chunk size and overlap
- Vector retrieval with Qdrant or Chroma
- Lightweight reranking layer on top of vector similarity
- Grounded answers with source labels like `[Source 1]`
- Citation objects and retrieved evidence returned in the API
- Token and cost estimates for OpenAI-compatible mode
- Evaluation dashboard with baseline faithfulness/relevancy/context metrics
- Docker Compose stack with backend, frontend, and Qdrant
- Pytest coverage for chunking, vector store behavior, and RAG pipeline output

## Tech Stack

- Python
- FastAPI
- SQLAlchemy
- Pydantic
- PyMuPDF
- BeautifulSoup
- Qdrant
- Chroma
- Streamlit
- Next.js
- Docker / Docker Compose
- Pytest

## Repository Layout

```text
.
├── backend
│   ├── app
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── schemas.py
│   │   ├── document_loader.py
│   │   ├── chunker.py
│   │   ├── embeddings.py
│   │   ├── vector_store.py
│   │   ├── reranker.py
│   │   ├── rag_pipeline.py
│   │   ├── evaluator.py
│   │   └── utils.py
│   ├── tests
│   ├── requirements.txt
│   └── Dockerfile
├── frontend
│   ├── streamlit_app.py
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/               # bonus Next.js UI kept from the local-first MVP
├── data
│   └── sample_docs
├── evals
│   └── sample_eval_questions.json
├── docker-compose.yml
├── Makefile
└── .env.example
```

## Environment Variables

Core variables are listed in [.env.example](/Users/xiangmao/CiteScope/.env.example) and [backend/.env.example](/Users/xiangmao/CiteScope/backend/.env.example).

Important ones:

- `OPENAI_API_KEY`
- `OPENAI_MODEL`
- `OPENAI_EMBEDDING_MODEL`
- `VECTOR_STORE_PROVIDER`
- `QDRANT_HOST`
- `QDRANT_PORT`
- `QDRANT_COLLECTION`
- `BACKEND_URL`
- `NEXT_PUBLIC_API_BASE_URL`

## Local Run

### Backend

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp backend/.env.example backend/.env
PYTHONPATH=backend uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Streamlit Frontend

```bash
pip install -r frontend/requirements.txt
streamlit run frontend/streamlit_app.py
```

### Next.js Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

## Docker Run

```bash
docker compose up --build
```

Then open:

- FastAPI docs: `http://localhost:8000/docs`
- Streamlit app: `http://localhost:8501`

## API Endpoints

Primary compatibility endpoints:

- `GET /`
- `POST /ingest/pdf`
- `POST /ingest/url`
- `POST /ask`
- `POST /eval/run`
- `POST /collection/clear`

Extended document workflow endpoints:

- `POST /documents/upload`
- `POST /documents/web`
- `GET /documents`
- `GET /documents/{document_id}`
- `POST /documents/{document_id}/index`
- `POST /chat/ask`
- `GET /eval/cases`
- `GET /eval/results`

## Example Workflow

1. Upload a PDF or submit a URL.
2. The backend parses content and preserves page-aware metadata.
3. Chunks are embedded and stored in Qdrant or Chroma.
4. Ask a question through `/ask` or the UI.
5. The backend retrieves top-k chunks, reranks them, and generates a grounded answer.
6. The response includes:
   - answer text
   - citation objects
   - retrieved chunks
   - similarity/rerank scores
   - token/cost estimate

## Evaluation

The repo includes [evals/sample_eval_questions.json](/Users/xiangmao/CiteScope/evals/sample_eval_questions.json) and a lightweight evaluation layer that reports:

- `retrieval_hit`
- `citation_correct`
- `answer_score`
- `faithfulness_score`
- `answer_relevancy_score`
- `context_precision_score`
- `context_recall_score`

This is intentionally a pragmatic MVP evaluator. It is Ragas-style in output shape, but implemented locally so the app remains runnable even without heavyweight evaluation dependencies.

## Tests

Run:

```bash
PYTHONPATH=backend .venv/bin/pytest backend/tests -q
```

Covered areas:

- chunk metadata preservation
- vector store upsert/query behavior
- grounded RAG pipeline output

## Known Tradeoffs

- Qdrant support is included for the resume-focused stack, but the repo still keeps Chroma as a local fallback.
- The evaluation layer is heuristic rather than a full Ragas integration.
- The existing Next.js UI is preserved because it is useful, but the Dockerized demo frontend is Streamlit to match the alternate project requirement more closely.
- OpenAI usage is configurable; if you leave providers in `local` mode, no OpenAI API calls are made.

## Future Improvements

- Add true neural reranking
- Add first-class Ragas integration
- Add citation click-through previews for PDFs
- Add batch eval dataset import/export
- Add hybrid BM25 + vector retrieval
