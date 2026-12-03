"""Searchable, chunked source evidence from local files, prepared excerpts or URLs."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sqlite3
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from html.parser import HTMLParser
from pathlib import Path
from shutil import copy2
from typing import Any

import httpx

from policy_port import adapter as policy_adapter

from .corpus import load_corpus
from .models import Source, SourceList

_SUPPORTED = {".pdf", ".txt", ".html", ".htm", ".md"}
_CHUNK_SIZE = 3000
_PDF: Any = importlib.import_module("pymupdf")


_HIDDEN_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button", "svg"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _HIDDEN_TAGS:
            self.hidden += 1
        elif tag in {"p", "div", "li", "br", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _HIDDEN_TAGS and self.hidden:
            self.hidden -= 1
        elif tag in {"p", "div", "li", "br", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _extract_text(path: Path) -> list[tuple[str, str]]:
    if path.suffix.lower() == ".pdf":
        with _PDF.open(path) as document:
            return [(f"page {number}", page.get_text()) for number, page in enumerate(document, 1)]
    content = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in {".html", ".htm"}:
        parser = _TextExtractor()
        parser.feed(content)
        content = "".join(parser.parts)
    return [("text", content)]


def _chunks(text: str) -> list[str]:
    paragraphs = [part.strip() for part in text.splitlines() if part.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > _CHUNK_SIZE:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(paragraph[:_CHUNK_SIZE])
            paragraph = paragraph[_CHUNK_SIZE:]
        if current and len(current) + len(paragraph) + 1 > _CHUNK_SIZE:
            chunks.append(current)
            current = ""
        current = f"{current}\n{paragraph}" if current else paragraph
    if current:
        chunks.append(current)
    return chunks


def _read_metadata(directory: Path) -> dict[str, dict[str, Any]]:
    """Optional `metadata.json`: {"<relative path>": {"edition": str, "year": int}}."""
    path = directory / "metadata.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _source_id(relative: str, content_hash: str) -> str:
    return "doc-" + _digest(f"{relative}\0{content_hash}".encode("utf-8"))[:20]


@dataclass(frozen=True)
class Loaded:
    """Extracted source text. Each passage is (id or None, locator, text, cited source IDs)."""

    passages: list[tuple[str | None, str, str, tuple[str, ...]]]
    content_hash: str
    page_count: int = 0
    blank_pages: int = 0
    error: str = ""
    warning: str = ""


@dataclass(frozen=True)
class Entry:
    source: Source
    origin: dict[str, str]
    load: Callable[[], Loaded]
    eager: bool


def _load_file(path: Path, destination: Path) -> Loaded:
    content_hash = _digest(path.read_bytes())
    destination.mkdir(parents=True, exist_ok=True)
    copy = destination / path.name
    if copy.resolve() != path.resolve():
        copy2(path, copy)
    pdf = path.suffix.lower() == ".pdf"
    try:
        pages = _extract_text(copy)
    except Exception as exception:
        return Loaded([], content_hash, error=f"{type(exception).__name__}: {exception}")
    passages: list[tuple[str | None, str, str, tuple[str, ...]]] = [
        (None, f"{page_locator}, chunk {number}", text, ())
        for page_locator, page_text in pages
        for number, text in enumerate(_chunks(page_text), 1)
    ]
    blank_pages = sum(not text.strip() for _, text in pages) if pdf else 0
    return Loaded(
        passages,
        content_hash,
        page_count=len(pages),
        blank_pages=blank_pages,
        error="No extractable text; file may be scanned or blank." if pdf and not passages else "",
        warning=f"{blank_pages} PDF page(s) had no extractable text." if blank_pages else "",
    )


_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "text/html": ".html",
    "application/xhtml+xml": ".html",
    "text/plain": ".txt",
    "text/markdown": ".md",
}
_MAX_DOWNLOAD = 25_000_000


def default_cache() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "claim-chain"


@policy_adapter.authorize_fetch
def fetch(url: str, cache: Path) -> Path:
    """Download a URL once into the shared cache and return the cached file."""
    folder = cache / _digest(url.encode("utf-8"))[:24]
    cached = sorted(folder.glob("source.*")) if folder.is_dir() else []
    if cached:
        return cached[0]
    response = httpx.get(url, follow_redirects=True, timeout=30, headers={"User-Agent": "claim-chain/0.1"})
    response.raise_for_status()
    if len(response.content) > _MAX_DOWNLOAD:
        raise ValueError(f"Download exceeds {_MAX_DOWNLOAD} bytes.")
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    url_suffix = Path(httpx.URL(url).path).suffix.lower()
    suffix = _CONTENT_TYPES.get(content_type) or (url_suffix if url_suffix in _SUPPORTED else ".html")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "url.txt").write_text(url, encoding="utf-8")
    partial = folder / "download.part"
    partial.write_bytes(response.content)
    path = folder / f"source{suffix}"
    partial.replace(path)
    return path


def _load_url(url: str, cache: Path, destination: Path) -> Loaded:
    try:
        path = fetch(url, cache)
    except (httpx.HTTPError, OSError, ValueError) as error:
        return Loaded([], "", error=f"Fetch failed for {url}: {type(error).__name__}: {error}")
    return _load_file(path, destination)


def _excerpts(source: Source) -> Loaded:
    return Loaded(
        [(p.id, p.locator, p.text, p.cites) for p in source.passages],
        _digest(source.model_dump_json().encode("utf-8")),
    )


class DocumentStore:
    """Indexes sources in an archive-local SQLite database, loading lazy sources on first use."""

    def __init__(self, archive: Path, entries: Sequence[Entry]) -> None:
        self.archive = archive.resolve()
        self.archive.mkdir(parents=True, exist_ok=True)
        self.database = self.archive / "documents.sqlite3"
        self._entries = {entry.source.id: entry for entry in entries}
        if len(self._entries) != len(entries):
            raise ValueError("Source IDs must be unique.")
        self.sources = tuple(entry.source for entry in entries)
        self._lock = threading.Lock()
        self._initialize()
        with self._connect() as connection:
            existing = {row[0] for row in connection.execute("SELECT id FROM sources")}
            for source_id in existing - self._entries.keys():
                self._delete(connection, source_id)
            for entry in entries:
                if entry.eager:
                    self._store(connection, entry.source.id, entry.load())
                else:
                    connection.execute(
                        "DELETE FROM sources WHERE id = ? AND chunk_count = 0 AND error != ''",
                        (entry.source.id,),
                    )
                    connection.execute(
                        "INSERT OR IGNORE INTO sources VALUES (?, '', 0, 0, 0, '', '', 0)",
                        (entry.source.id,),
                    )

    @classmethod
    def from_directory(cls, directory: Path, archive: Path) -> DocumentStore:
        directory = directory.resolve()
        resolved = archive.resolve()
        if resolved == directory or directory in resolved.parents:
            raise ValueError("Archive must be outside the documents directory.")
        if not directory.is_dir():
            raise NotADirectoryError(directory)
        metadata = _read_metadata(directory)
        entries: list[Entry] = []
        for path in sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in _SUPPORTED):
            relative = path.relative_to(directory).as_posix()
            source_id = _source_id(relative, _digest(path.read_bytes()))
            details = metadata.get(relative, {})
            source = Source(
                id=source_id, title=path.name, edition=str(details.get("edition", path.name)),
                year=int(details.get("year", 0)), passages=(),
            )
            entries.append(Entry(source, {"path": relative}, partial(_load_file, path, resolved / source_id), True))
        return cls(archive, entries)

    @classmethod
    def from_corpus(cls, path: Path, archive: Path) -> DocumentStore:
        """Serve prepared excerpts; each excerpt passage becomes one chunk with its ID and citations."""
        corpus = load_corpus(path)
        entries = [
            Entry(
                source.model_copy(update={"passages": ()}),
                {"corpus": path.name},
                partial(_excerpts, source),
                True,
            )
            for source in corpus.sources
        ]
        return cls(archive, entries)

    @classmethod
    @policy_adapter.record_source_list
    def from_urls(cls, path: Path, archive: Path, cache: Path) -> DocumentStore:
        """Serve a URL list; each URL is downloaded (or read from cache) on first search or read."""
        listing = SourceList.model_validate_json(path.read_text(encoding="utf-8"))
        entries: list[Entry] = []
        for ref in listing.sources:
            source_id = ref.id or "url-" + _digest(ref.url.encode("utf-8"))[:12]
            source = Source(
                id=source_id, title=ref.title or ref.url, edition=ref.edition or ref.title or ref.url,
                year=ref.year, passages=(),
            )
            destination = archive.resolve() / source_id
            entries.append(Entry(source, {"url": ref.url}, partial(_load_url, ref.url, cache, destination), False))
        if not set(listing.seeds) <= {entry.source.id for entry in entries}:
            raise ValueError("Seeds must name listed source IDs.")
        return cls(archive, entries)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS sources ("
                "id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, chunk_count INTEGER NOT NULL, "
                "page_count INTEGER NOT NULL, blank_pages INTEGER NOT NULL, "
                "error TEXT NOT NULL, warning TEXT NOT NULL, loaded INTEGER NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS chunks ("
                "id TEXT PRIMARY KEY, source_id TEXT NOT NULL, number INTEGER NOT NULL, "
                "locator TEXT NOT NULL, text TEXT NOT NULL, cites TEXT NOT NULL, UNIQUE(source_id, number))"
            )
            connection.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(chunk_id UNINDEXED, source_id UNINDEXED, text)")

    @staticmethod
    def _delete(connection: sqlite3.Connection, source_id: str) -> None:
        connection.execute("DELETE FROM chunk_search WHERE source_id = ?", (source_id,))
        connection.execute("DELETE FROM chunks WHERE source_id = ?", (source_id,))
        connection.execute("DELETE FROM sources WHERE id = ?", (source_id,))

    def _store(self, connection: sqlite3.Connection, source_id: str, loaded: Loaded) -> None:
        self._delete(connection, source_id)
        connection.execute(
            "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
            (source_id, loaded.content_hash, len(loaded.passages), loaded.page_count,
             loaded.blank_pages, loaded.error, loaded.warning),
        )
        for number, (given_id, locator, text, cites) in enumerate(loaded.passages, 1):
            passage_id = given_id or "passage-" + _digest(f"{source_id}\0{number}\0{locator}\0{text}".encode("utf-8"))[:24]
            connection.execute(
                "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
                (passage_id, source_id, number, locator, text, json.dumps(list(cites))),
            )
            connection.execute("INSERT INTO chunk_search VALUES (?, ?, ?)", (passage_id, source_id, text))

    def list_sources(self) -> dict[str, Any]:
        with self._connect() as connection:
            rows = {row["id"]: row for row in connection.execute("SELECT * FROM sources").fetchall()}
        return {"sources": [
            {
                **source.model_dump(mode="json"),
                "manifest": {
                    **self._entries[source.id].origin,
                    "loaded": bool(rows[source.id]["loaded"]),
                    **{key: rows[source.id][key] for key in (
                        "content_hash", "chunk_count", "page_count", "blank_pages", "error", "warning",
                    )},
                },
            }
            for source in self.sources
        ]}

    def search_source(self, source_id: str, query: str, limit: int = 5) -> dict[str, Any]:
        self._require_source(source_id)
        if not query.strip():
            raise ValueError("Search query must not be empty.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT c.id, c.number, c.locator, snippet(chunk_search, 2, '', '', ' … ', 18) AS snippet "
                "FROM chunk_search JOIN chunks c ON c.id = chunk_search.chunk_id "
                "WHERE chunk_search MATCH ? AND c.source_id = ? ORDER BY rank LIMIT ?",
                (query, source_id, max(1, min(limit, 10))),
            ).fetchall()
        matches = [
            {"id": row["id"], "chunk": row["number"], "locator": row["locator"], "snippet": row["snippet"]}
            for row in rows
        ]
        return {"source_id": source_id, "matches": matches}

    def read_source(self, source_id: str, start: int = 1, count: int = 1) -> dict[str, Any]:
        self._require_source(source_id)
        if start < 1 or count < 1:
            raise ValueError("start and count must be positive.")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, number, locator, text, cites FROM chunks WHERE source_id = ? AND number >= ? ORDER BY number LIMIT ?",
                (source_id, start, min(count, 3)),
            ).fetchall()
        passages = [
            {"id": row["id"], "chunk": row["number"], "locator": row["locator"], "text": row["text"],
             "cites": json.loads(row["cites"])}
            for row in rows
        ]
        return {"source_id": source_id, "passages": passages}

    def _require_source(self, source_id: str) -> None:
        """Load a lazy source on first use; report a source with no usable text as an error."""
        if source_id not in self._entries:
            raise KeyError(f"Unknown source: {source_id}")
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
            if not row["loaded"]:
                self._store(connection, source_id, self._entries[source_id].load())
                row = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if not row["chunk_count"] and row["error"]:
            raise ValueError(row["error"])

    def dispatch(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "list_sources":
            return self.list_sources()
        if name == "search_source":
            return self.search_source(str(args["source_id"]), str(args["query"]), int(args.get("limit", 5)))
        if name == "read_source":
            return self.read_source(str(args["source_id"]), int(args.get("start", 1)), int(args.get("count", 1)))
        raise ValueError(f"Unknown document tool: {name}")
