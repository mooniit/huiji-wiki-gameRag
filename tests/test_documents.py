from pathlib import Path

from game_rag_app.sources.documents import (
    DedupIndex,
    DocumentRecord,
    extract_txt,
    prepare_document,
)


def test_extract_txt_utf8(tmp_path: Path) -> None:
    file_path = tmp_path / "guide.txt"
    file_path.write_text("第一章\n攻略内容", encoding="utf-8")

    assert extract_txt(file_path) == "第一章\n攻略内容"


def test_prepare_document_reports_duplicate_file(tmp_path: Path) -> None:
    file_path = tmp_path / "guide.txt"
    file_path.write_text("攻略内容", encoding="utf-8")
    dedup = DedupIndex()
    first = prepare_document(file_path, "kb-1", dedup)
    second = prepare_document(file_path, "kb-1", dedup)

    assert isinstance(first, DocumentRecord)
    assert second == "duplicate_file"


def test_prepare_document_reports_duplicate_content(tmp_path: Path) -> None:
    first_path = tmp_path / "a.txt"
    second_path = tmp_path / "b.txt"
    first_path.write_text("攻略   内容", encoding="utf-8")
    second_path.write_text("攻略 内容", encoding="utf-8")
    dedup = DedupIndex()

    assert isinstance(prepare_document(first_path, "kb-1", dedup), DocumentRecord)
    assert prepare_document(second_path, "kb-1", dedup) == "duplicate_content"
