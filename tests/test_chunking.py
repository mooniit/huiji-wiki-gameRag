from game_rag_app.rag.chunking import (
    Chunk,
    chunk_text,
    normalize_text,
    sha256_bytes,
    sha256_text,
)


def test_sha256_bytes_is_stable() -> None:
    assert sha256_bytes(b"abc") == sha256_bytes(b"abc")
    assert sha256_bytes(b"abc") != sha256_bytes(b"abcd")


def test_normalize_text_collapses_whitespace() -> None:
    assert normalize_text("  A\n\n B\tC  ") == "A B C"


def test_chunk_text_keeps_target_size() -> None:
    text = "段落一。" * 180 + "\n\n" + "段落二。" * 180
    chunks = chunk_text(text, source_id="source-a", target_min=600, target_max=1000, overlap=120)

    assert all(isinstance(chunk, Chunk) for chunk in chunks)
    assert len(chunks) >= 2
    assert all(len(chunk.text) <= 1000 for chunk in chunks)
    assert all(chunk.chunk_hash == sha256_text(normalize_text(chunk.text)) for chunk in chunks)
