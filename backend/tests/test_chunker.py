from app.services.chunking import build_chunks


def test_build_chunks_preserves_pdf_metadata() -> None:
    chunks = build_chunks(
        document_id=7,
        title="sample-paper",
        source_type="pdf",
        source_path="/tmp/sample-paper.pdf",
        sections=[
            {
                "text": "Paragraph one.\n\nParagraph two with enough text to remain in the same chunk.",
                "page_number": 3,
                "section_title": "Introduction",
            }
        ],
        chunk_size_chars=120,
        overlap_chars=20,
    )

    assert chunks
    assert chunks[0]["page_number"] == 3
    assert chunks[0]["section_title"] == "Introduction"
    assert '"document_id": 7' in chunks[0]["metadata_json"]
    assert '"source_name": "sample-paper"' in chunks[0]["metadata_json"]
