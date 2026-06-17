from __future__ import annotations

import os

import requests
import streamlit as st


BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")


def backend_get(path: str):
    response = requests.get(f"{BACKEND_URL}{path}", timeout=60)
    response.raise_for_status()
    return response.json()


def backend_post(path: str, *, json_body=None, files=None):
    response = requests.post(f"{BACKEND_URL}{path}", json=json_body, files=files, timeout=120)
    response.raise_for_status()
    return response.json()


st.set_page_config(page_title="CiteScope RAG Assistant", page_icon="📚", layout="wide")
st.title("CiteScope RAG Assistant")
st.caption("Citation-grounded RAG assistant with ingestion, retrieval, reranking, answer traces, and evals.")

with st.sidebar:
    st.subheader("Backend")
    st.write(BACKEND_URL)
    if st.button("Check API health"):
        try:
            st.success(backend_get("/"))
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))

col_upload, col_url = st.columns(2)

with col_upload:
    st.subheader("Upload PDF")
    uploaded_file = st.file_uploader("Choose a PDF", type=["pdf"])
    if st.button("Ingest PDF", disabled=uploaded_file is None):
        try:
            payload = backend_post(
                "/ingest/pdf",
                files={"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")},
            )
            st.success(f"Ingested {payload['title']} with status {payload['status']}")
            st.json(payload)
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))

with col_url:
    st.subheader("Ingest URL")
    url = st.text_input("Web page URL", placeholder="https://example.com/article")
    if st.button("Ingest URL", disabled=not url.strip()):
        try:
            payload = backend_post("/ingest/url", json_body={"url": url.strip()})
            st.success(f"Ingested {payload['title']} with status {payload['status']}")
            st.json(payload)
        except Exception as exc:  # noqa: BLE001
            st.error(str(exc))

st.subheader("Ask a question")
question = st.text_area("Question", placeholder="What does the uploaded material say about the main outcome?")
top_k = st.slider("Top-k retrieved chunks", min_value=1, max_value=10, value=5)

if st.button("Run RAG", disabled=not question.strip()):
    try:
        payload = backend_post("/ask", json_body={"question": question.strip(), "top_k": top_k})
        st.markdown("### Answer")
        st.write(payload["answer"])
        st.markdown("### Token / Cost Estimate")
        st.json(payload["token_usage"])
        st.markdown("### Citations")
        st.json(payload["citations"])
        st.markdown("### Retrieved Chunks")
        st.json(payload["retrieved_chunks"])
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))

st.subheader("Evaluation Dashboard")
if st.button("Run Eval Suite"):
    try:
        payload = backend_post("/eval/run")
        st.success(f"Ran {payload['total_cases']} eval cases.")
        st.dataframe(payload["results"], use_container_width=True)
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))

if st.button("Clear Vector Collection"):
    try:
        payload = backend_post("/collection/clear")
        st.warning(payload["message"])
    except Exception as exc:  # noqa: BLE001
        st.error(str(exc))
