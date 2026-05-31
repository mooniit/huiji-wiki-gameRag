from dataclasses import dataclass
import hashlib
import re


@dataclass(frozen=True)
class Chunk:
    text: str
    source_id: str
    index: int
    chunk_hash: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _split_long_text(text: str, target_max: int, overlap: int) -> list[str]:
    parts: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + target_max, len(text))
        parts.append(text[start:end].strip())
        if end == len(text):
            break
        start = max(0, end - overlap)
    return [part for part in parts if part]


def chunk_text(
    text: str,
    source_id: str,
    target_min: int = 600,
    target_max: int = 1000,
    overlap: int = 150,
) -> list[Chunk]:
    normalized = normalize_text(text)
    if not normalized:
        return []

    paragraphs = [normalize_text(part) for part in re.split(r"\n\s*\n", text) if normalize_text(part)]
    chunks_raw: list[str] = []
    current = ""

    for paragraph in paragraphs or [normalized]:
        if len(paragraph) > target_max:
            if current:
                chunks_raw.append(current)
                current = ""
            chunks_raw.extend(_split_long_text(paragraph, target_max, overlap))
            continue

        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= target_max:
            current = candidate
        else:
            if current:
                chunks_raw.append(current)
            current = paragraph

    if current:
        chunks_raw.append(current)

    merged: list[str] = []
    buffer = ""
    for raw in chunks_raw:
        candidate = f"{buffer}\n\n{raw}".strip() if buffer else raw
        if len(candidate) < target_min:
            buffer = candidate
        else:
            merged.append(candidate)
            buffer = ""
    if buffer:
        merged.append(buffer)

    result: list[Chunk] = []
    for index, raw in enumerate(merged):
        chunk_body = raw[:target_max]
        norm = normalize_text(chunk_body)
        result.append(
            Chunk(
                text=chunk_body,
                source_id=source_id,
                index=index,
                chunk_hash=sha256_text(norm),
            )
        )
    return result
