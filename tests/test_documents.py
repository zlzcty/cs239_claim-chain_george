from pathlib import Path
import importlib
import json
from typing import Any

import httpx
import pytest

from claim_chain.documents import DocumentStore
from claim_chain.models import Corpus, Passage, Source

pymupdf: Any = importlib.import_module("pymupdf")


def test_ingests_sources_and_returns_search_snippets_and_passages(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    nested = documents / "nested"
    nested.mkdir(parents=True)
    (nested / "guide.md").write_text("First paragraph.\n\nEvidence lives here.", encoding="utf-8")
    (documents / "page.html").write_text(
        "<nav>menu links</nav><h1>Title</h1><p>Useful HTML evidence.</p><script>hidden token</script>",
        encoding="utf-8",
    )
    store = DocumentStore.from_directory(documents, tmp_path / "archive")

    listed = store.list_sources()["sources"]
    assert len(listed) == 2
    markdown = next(source for source in listed if source["title"] == "guide.md")
    assert markdown["year"] == 0
    assert markdown["passages"] == []
    assert markdown["manifest"]["chunk_count"] == 1
    assert markdown["manifest"]["path"] == "nested/guide.md"
    assert len(markdown["manifest"]["content_hash"]) == 64
    assert (tmp_path / "archive" / markdown["id"] / "guide.md").is_file()

    matches = store.search_source(markdown["id"], "Evidence", limit=5)["matches"]
    assert len(matches) == 1
    assert "Evidence lives here." in matches[0]["snippet"]
    assert "text" not in matches[0]

    passages = store.read_source(markdown["id"], start=matches[0]["chunk"])["passages"]
    assert passages == [
        {
            "id": matches[0]["id"],
            "chunk": matches[0]["chunk"],
            "locator": "text, chunk 1",
            "text": "First paragraph.\nEvidence lives here.",
            "cites": [],
        }
    ]
    html_source = next(source for source in listed if source["title"] == "page.html")
    html_text = store.read_source(html_source["id"])["passages"][0]["text"]
    assert "hidden" not in html_text
    assert "menu links" not in html_text


def test_pdf_passages_keep_page_locations(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    pdf_path = documents / "report.pdf"
    with pymupdf.open() as document:
        first = document.new_page()
        first.insert_text((72, 72), "Alpha page evidence")
        second = document.new_page()
        second.insert_text((72, 72), "Beta page evidence")
        document.new_page()
        document.save(pdf_path)

    store = DocumentStore.from_directory(documents, tmp_path / "archive")
    source = store.sources[0]
    result = store.read_source(source.id, count=2)["passages"]
    assert [passage["locator"] for passage in result] == ["page 1, chunk 1", "page 2, chunk 1"]
    assert [passage["text"].strip() for passage in result] == [
        "Alpha page evidence",
        "Beta page evidence",
    ]
    manifest = store.list_sources()["sources"][0]["manifest"]
    assert manifest["blank_pages"] == 1
    assert "1 PDF page" in manifest["warning"]


def test_extraction_failure_is_reported_without_skipping_other_sources(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "broken.pdf").write_bytes(b"not a PDF")
    (documents / "notes.txt").write_text("Available evidence.", encoding="utf-8")
    with pymupdf.open() as pdf:
        pdf.new_page()
        pdf.save(documents / "scanned.pdf")

    store = DocumentStore.from_directory(documents, tmp_path / "archive")
    sources = store.list_sources()["sources"]
    broken = next(source for source in sources if source["title"] == "broken.pdf")
    scanned = next(source for source in sources if source["title"] == "scanned.pdf")
    available = next(source for source in sources if source["title"] == "notes.txt")

    assert "error" in broken["manifest"]
    assert broken["manifest"]["chunk_count"] == 0
    assert "scanned or blank" in scanned["manifest"]["error"]
    assert scanned["manifest"]["page_count"] == 1
    assert store.read_source(available["id"])["passages"][0]["text"] == "Available evidence."


def test_changed_content_gets_new_source_identity_and_read_count_is_bounded(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    source_path = documents / "long.txt"
    source_path.write_text("\n".join(f"needle {index} " + "x" * 3000 for index in range(12)), encoding="utf-8")
    archive = tmp_path / "archive"

    first_store = DocumentStore.from_directory(documents, archive)
    first_id = first_store.sources[0].id
    assert len(first_store.search_source(first_id, "needle", limit=50)["matches"]) == 10
    assert len(first_store.read_source(first_id, count=50)["passages"]) == 3

    source_path.write_text("replacement", encoding="utf-8")
    second_store = DocumentStore.from_directory(documents, archive)
    assert second_store.sources[0].id != first_id
    assert second_store.list_sources()["sources"][0]["manifest"]["chunk_count"] == 1


def test_archive_cannot_be_nested_in_documents(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()

    try:
        DocumentStore.from_directory(documents, documents / "archive")
    except ValueError as error:
        assert "outside" in str(error)
    else:
        raise AssertionError("Nested archive should be rejected")


def test_metadata_file_supplies_edition_and_year(tmp_path: Path) -> None:
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "register.md").write_text("Entry.", encoding="utf-8")
    (documents / "metadata.json").write_text(
        '{"register.md": {"edition": "first edition", "year": 1923}}', encoding="utf-8"
    )
    [source] = DocumentStore.from_directory(documents, tmp_path / "archive").list_sources()["sources"]
    assert (source["edition"], source["year"]) == ("first edition", 1923)


def test_corpus_excerpts_keep_passage_ids_and_cites(tmp_path: Path) -> None:
    corpus = Corpus(claim="Bridge opened", seeds=("a",), sources=(
        Source(id="a", title="A", edition="1", year=1920, passages=(
            Passage(id="a-p1", locator="p. 1", text="See the Register.", cites=("b",)),
            Passage(id="a-p2", locator="p. 2", text="The bridge opened in 1920."),
        )),
        Source(id="b", title="B", edition="1", year=1900, passages=(
            Passage(id="b-p1", locator="p. 9", text="Register entry."),
        )),
    ))
    path = tmp_path / "corpus.json"
    path.write_text(corpus.model_dump_json(), encoding="utf-8")
    store = DocumentStore.from_corpus(path, tmp_path / "archive")

    listed = store.list_sources()["sources"]
    assert [source["passages"] for source in listed] == [[], []]
    assert listed[0]["manifest"]["corpus"] == "corpus.json"
    assert (listed[0]["manifest"]["loaded"], listed[0]["manifest"]["chunk_count"]) == (True, 2)

    assert store.read_source("a", count=2)["passages"] == [
        {"id": "a-p1", "chunk": 1, "locator": "p. 1", "text": "See the Register.", "cites": ["b"]},
        {"id": "a-p2", "chunk": 2, "locator": "p. 2", "text": "The bridge opened in 1920.", "cites": []},
    ]
    assert store.search_source("a", "bridge")["matches"][0]["id"] == "a-p2"


class FakeResponse:
    def __init__(self, content: bytes, content_type: str) -> None:
        self.content = content
        self.headers = {"content-type": content_type}

    def raise_for_status(self) -> None:
        return None


def url_list(tmp_path: Path, *urls: str) -> Path:
    path = tmp_path / "urls.json"
    path.write_text(json.dumps({"sources": [{"url": url, "id": f"s{n}"} for n, url in enumerate(urls)]}), encoding="utf-8")
    return path


def test_url_sources_download_on_first_read_and_reuse_the_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "https://example.test/register.txt"
    fetched: list[str] = []

    def fake_get(address: str, **options: object) -> FakeResponse:
        fetched.append(address)
        return FakeResponse(b"The bridge opened in 1920.", "text/plain; charset=utf-8")

    monkeypatch.setattr("claim_chain.documents.httpx.get", fake_get)
    path = url_list(tmp_path, url)
    cache = tmp_path / "cache"

    store = DocumentStore.from_urls(path, tmp_path / "archive", cache)
    manifest = store.list_sources()["sources"][0]["manifest"]
    assert fetched == []
    assert (manifest["url"], manifest["loaded"], manifest["chunk_count"]) == (url, False, 0)

    assert store.read_source("s0")["passages"][0]["text"] == "The bridge opened in 1920."
    store.read_source("s0")
    assert fetched == [url]
    assert store.list_sources()["sources"][0]["manifest"]["loaded"] is True

    second = DocumentStore.from_urls(path, tmp_path / "second-archive", cache)
    assert second.read_source("s0")["passages"][0]["text"] == "The bridge opened in 1920."
    assert fetched == [url]


def test_url_fetch_failure_is_a_read_error_but_sources_still_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offline(address: str, **options: object) -> FakeResponse:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr("claim_chain.documents.httpx.get", offline)
    store = DocumentStore.from_urls(url_list(tmp_path, "https://example.test/a"), tmp_path / "archive", tmp_path / "cache")

    with pytest.raises(ValueError, match="Fetch failed"):
        store.read_source("s0")
    with pytest.raises(ValueError, match="Fetch failed"):
        store.search_source("s0", "bridge")
    [listed] = store.list_sources()["sources"]
    assert listed["manifest"]["chunk_count"] == 0
    assert "ConnectError" in listed["manifest"]["error"]
