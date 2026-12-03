"""MCP stdio server for document, excerpt and URL evidence."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .documents import DocumentStore, default_cache


def create_server(store: DocumentStore) -> FastMCP:
    server = FastMCP("claim-chain-documents")

    @server.tool()
    def list_sources() -> dict[str, Any]:
        """List available document sources."""
        return store.list_sources()

    @server.tool()
    def search_source(source_id: str, query: str, limit: int = 5) -> dict[str, Any]:
        """Find matching chunk snippets without opening full evidence."""
        return store.search_source(source_id, query, limit)

    @server.tool()
    def read_source(source_id: str, start: int = 1, count: int = 1) -> dict[str, Any]:
        """Read numbered source chunks as full evidence passages."""
        return store.read_source(source_id, start, count)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve source evidence over MCP stdio.")
    origin = parser.add_mutually_exclusive_group(required=True)
    origin.add_argument("--documents", type=Path, help="Directory of local files")
    origin.add_argument("--corpus", type=Path, help="Prepared excerpt corpus JSON")
    origin.add_argument("--sources", type=Path, help="URL list JSON, fetched on first use")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=default_cache())
    args = parser.parse_args()
    if args.documents:
        store = DocumentStore.from_directory(args.documents, args.archive)
    elif args.corpus:
        store = DocumentStore.from_corpus(args.corpus, args.archive)
    else:
        store = DocumentStore.from_urls(args.sources, args.archive, args.cache)
    create_server(store).run(transport="stdio")


if __name__ == "__main__":
    main()
