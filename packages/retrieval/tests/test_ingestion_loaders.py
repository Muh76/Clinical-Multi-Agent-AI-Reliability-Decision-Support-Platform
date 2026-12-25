import asyncio
from collections.abc import Iterator
from pathlib import Path
from threading import get_ident

import pytest
from clinical_ai_retrieval.ingestion import DirectoryLoader
from clinical_ai_retrieval.schemas import EvidenceSourceType


def test_directory_loader_keeps_file_io_off_event_loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "b.txt").write_text("second", encoding="utf-8")
    (tmp_path / "a.txt").write_text("first", encoding="utf-8")
    records = tmp_path / "records.json"
    records.write_text('[{"abstract":"third","id":"synthetic"}]', encoding="utf-8")

    loop_thread = get_ident()
    glob = Path.glob
    read_text = Path.read_text

    def checked_glob(path: Path, pattern: str) -> Iterator[Path]:
        # Directory I/O occurs when the iterator is consumed.
        assert get_ident() != loop_thread
        yield from glob(path, pattern)

    def checked_read(path: Path, *, encoding: str) -> str:
        assert get_ident() != loop_thread
        return read_text(path, encoding=encoding)

    monkeypatch.setattr(Path, "glob", checked_glob)
    monkeypatch.setattr(Path, "read_text", checked_read)
    loader = DirectoryLoader(EvidenceSourceType.SYNTHETIC_PROTOCOL)
    documents = asyncio.run(loader.load(str(tmp_path)))

    assert [doc.raw_text for doc in documents] == ["first", "second", "third"]
    assert documents[2].source_uri == f"{records}#0"
    assert documents[2].raw_metadata == {"id": "synthetic"}
