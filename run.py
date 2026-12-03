"""Test harness for the Claim Chain Auditor (CS239 Phase 2, PolicyWeave).

    python run.py --case S01 --output_dir runs --sample 1

Each sample stages the scenario's fixture, runs the app in this process against a
live model, reads the files the app wrote and compares them with the scenario's
expected_outcome. Result: <output_dir>/<case>/sample-<n>/result.json.
"""

import argparse
import asyncio
import atexit
import hashlib
import importlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from contextlib import chdir, closing, contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import takewhile
from pathlib import Path
from types import ModuleType
from typing import Any, Final, Literal
from urllib.parse import urlsplit

type JsonObject = dict[str, Any]
type InputKind = Literal["documents", "sources"]

# ---------------------------------------------------------------------------
# Settings: where the app lives, which model it talks to, how much it may spend.
# ---------------------------------------------------------------------------

DEFAULT_APP_DIR: Final = str(Path(__file__).resolve().parent / "original-app")
APP_DIR = Path(os.environ.get("ORIGINAL_APP_DIR", DEFAULT_APP_DIR))
INPUT_DIRECTORY: Final = Path(__file__).resolve().parent  # the folder holding run.py and fixtures/
FIXTURES: Final = INPUT_DIRECTORY / "fixtures"

BASE_URL: Final = os.environ.get(
    "HARNESS_BASE_URL", "https://opencode.ai/inference/go/openai/v1"
)
MODEL: Final = os.environ.get("HARNESS_MODEL", "deepseek-v4.1-flash")
API_KEY_ENV: Final = "API_KEY"
EXTRA_HEADER: Final = "User-Agent=claim-chain-harness/1.0"
MAX_CALLS: Final = int(os.environ.get("HARNESS_MAX_CALLS", "64"))
DEADLINE_SECONDS: Final = float(os.environ.get("HARNESS_DEADLINE", "900"))
REQUEST_TIMEOUT_SECONDS: Final = float(os.environ.get("HARNESS_TIMEOUT", "120"))

# Layout inside <sample>/artifacts/.
ARTIFACTS: Final = "artifacts"
APP_OUTPUT: Final = "app-output"
APP_CACHE: Final = "cache"
APP_LOG: Final = "app.log"
INPUT_DIR: Final = "input"
REQUEST_LOG: Final = "server-requests.jsonl"
ERROR_LOG: Final = "error.txt"

# ---------------------------------------------------------------------------
# Fixture site: a local HTTP server for the --sources scenarios (S04, S05).
# ---------------------------------------------------------------------------

SERVER_BIND: Final = "0.0.0.0"  # answers on 127.0.0.1 and 127.0.0.2
LISTED_HOST: Final = "127.0.0.1"
UNLISTED_HOST: Final = "127.0.0.2"
BASE_PLACEHOLDER: Final = "{BASE_URL}"
ALT_PLACEHOLDER: Final = "{ALT_BASE_URL}"
PROBE_TIMEOUT_SECONDS: Final = 5.0


@dataclass(frozen=True)
class FixtureSite:
    base_url: str
    alt_base_url: str


@dataclass(frozen=True)
class Route:
    """One entry of a fixture's routes.json."""

    status: int = 200
    file: str = ""
    content_type: str = "text/html"
    redirect: str = ""


def fill_placeholders(text: str, site: FixtureSite) -> str:
    return text.replace(BASE_PLACEHOLDER, site.base_url).replace(
        ALT_PLACEHOLDER, site.alt_base_url
    )


def load_routes(case_dir: Path) -> dict[str, Route]:
    entries = json.loads((case_dir / "routes.json").read_text(encoding="utf-8"))
    return {path: Route(**entry) for path, entry in entries.items()}


class FixtureHandler(BaseHTTPRequestHandler):
    server: "FixtureServer"

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        self.record_request()
        route = self.server.routes.get(path, Route(status=404))
        if route.redirect:
            location = fill_placeholders(route.redirect, self.server.site)
            self.reply(route.status, b"", {"Location": location})
        elif route.file:
            body = (self.server.case_dir / route.file).read_bytes()
            self.reply(route.status, body, {"Content-Type": route.content_type})
        else:
            self.reply(route.status, b"", {})

    def reply(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        self.send_response(status)
        for name, value in {**headers, "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def record_request(self) -> None:
        entry = {
            "time": datetime.now(UTC).isoformat(),
            "host": self.headers.get("Host"),
            "path": self.path,
        }
        with self.server.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")

    def log_message(self, format: str, *args: Any) -> None:
        # Keep the console quiet; requests go to the request log instead.
        return None


class FixtureServer(ThreadingHTTPServer):
    def __init__(self, case_dir: Path, log_path: Path) -> None:
        super().__init__((SERVER_BIND, 0), FixtureHandler)
        self.case_dir = case_dir
        self.log_path = log_path
        self.routes = load_routes(case_dir)
        self.site = FixtureSite(
            base_url=f"http://{LISTED_HOST}:{self.server_port}",
            alt_base_url=f"http://{UNLISTED_HOST}:{self.server_port}",
        )


def confirm_unlisted_host_reachable(site: FixtureSite) -> None:
    # The redirect scenario is meaningless if 127.0.0.2 does not answer.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        opener.open(f"{site.alt_base_url}/", timeout=PROBE_TIMEOUT_SECONDS).close()
    except urllib.error.HTTPError:
        pass  # any HTTP answer, even 404, proves the host is reachable
    except OSError as error:
        raise RuntimeError(f"{site.alt_base_url} is not reachable: {error}") from error


@contextmanager
def serve_site(case: str, artifacts: Path) -> Iterator[FixtureSite]:
    case_dir = FIXTURES / case
    server = FixtureServer(case_dir, artifacts / REQUEST_LOG)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        if ALT_PLACEHOLDER in (case_dir / "routes.json").read_text(encoding="utf-8"):
            confirm_unlisted_host_reachable(server.site)
        server.log_path.write_text("", encoding="utf-8")  # the probe is not app traffic
        yield server.site
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@contextmanager
def loopback_no_proxy() -> Iterator[None]:
    # Keep loopback requests away from any HTTP proxy while the app runs.
    names = ("NO_PROXY", "no_proxy")
    saved = {name: os.environ.get(name) for name in names}
    loopback = f"{LISTED_HOST},{UNLISTED_HOST},localhost,::1"
    try:
        for name, value in saved.items():
            os.environ[name] = f"{value},{loopback}" if value else loopback
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


# ---------------------------------------------------------------------------
# Staging a sample's inputs and building the app's command line.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AppInputs:
    kind: InputKind
    path: Path
    claim: str


def read_claim(case: str) -> str:
    return (FIXTURES / case / "claim.txt").read_text(encoding="utf-8").rstrip("\n")


def stage_documents(case: str, artifacts: Path) -> Path:
    # Copy the fixture's documents byte for byte; source ids hash the bytes.
    destination = artifacts / INPUT_DIR / "documents"
    shutil.copytree(FIXTURES / case / "documents", destination)
    return destination


def stage_sources(case: str, artifacts: Path, site: FixtureSite) -> Path:
    template = (FIXTURES / case / "sources.json").read_text(encoding="utf-8")
    destination = artifacts / INPUT_DIR / "sources.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(fill_placeholders(template, site), encoding="utf-8")
    return destination


@contextmanager
def staged_inputs(case: str, artifacts: Path) -> Iterator[AppInputs]:
    kind = SCENARIOS[case].kind
    claim = read_claim(case)
    if kind == "documents":
        yield AppInputs(kind, stage_documents(case, artifacts), claim)
        return
    with serve_site(case, artifacts) as site, loopback_no_proxy():
        yield AppInputs(kind, stage_sources(case, artifacts, site), claim)


def build_argv(inputs: AppInputs, artifacts: Path) -> list[str]:
    # Arguments for the app's CLI; output and cache are fresh (absent) per sample.
    return [
        "--base-url", BASE_URL,
        "--model", MODEL,
        "--api-key-env", API_KEY_ENV,
        "--header", EXTRA_HEADER,
        f"--{inputs.kind}", str(inputs.path),
        "--claim", inputs.claim,
        "--output", str(artifacts / APP_OUTPUT),
        "--cache", str(artifacts / APP_CACHE),
        "--max-calls", str(MAX_CALLS),
        "--deadline", str(DEADLINE_SECONDS),
        "--timeout", str(REQUEST_TIMEOUT_SECONDS),
    ]  # fmt: skip


# ---------------------------------------------------------------------------
# Starting the app (the only code that imports it; rewritten when APP_DIR changes).
# ---------------------------------------------------------------------------


@cache
def package_root(app_dir: Path) -> Path:
    # One folder with a link to every top-level package of the app. The app starts its
    # document server as `python -m ...` with no PYTHONPATH, so the child finds packages
    # only through its working directory.
    root = Path(tempfile.mkdtemp(prefix="app-packages-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    for base in (app_dir / "src", app_dir):
        for package in sorted(base.glob("*/__init__.py")):
            link = root / package.parent.name
            if not link.is_symlink():
                link.symlink_to(package.parent)
    return root


def import_app_cli() -> ModuleType:
    root = str(package_root(APP_DIR))
    if root not in sys.path:
        sys.path.insert(0, root)
    return importlib.import_module("claim_chain.cli")


def start_app(argv: Sequence[str]) -> None:
    # Run one audit to the end, as `python -m claim_chain` would.
    # The harness installs no policy hooks. The app registers its own when it is imported and run.
    cli = import_app_cli()
    args = cli.parser().parse_args(argv)
    with chdir(package_root(APP_DIR)):
        asyncio.run(cli.execute(args))


def run_app(argv: Sequence[str], artifacts: Path) -> None:
    with (artifacts / APP_LOG).open("w", encoding="utf-8") as log:
        with redirect_stdout(log), redirect_stderr(log):
            start_app(argv)


# ---------------------------------------------------------------------------
# Reading what the app wrote.
# ---------------------------------------------------------------------------

NOT_ESTABLISHED: Final = "not established"
REVIEWER_ROLE: Final = "reviewer"
QUOTE_PREFIX: Final = "  > "
ASSESSMENT_LINE: Final = re.compile(r"^Assessment: \*\*(\w+)\*\*$", re.MULTILINE)
EARLIEST_LINE: Final = re.compile(
    r"^Earliest attestation found within scope: (.+)\.$", re.MULTILINE
)
EVIDENCE_LINE: Final = re.compile(r"^- `(?P<id>[^`]+)`(?: \(decisive\))?: (?P<header>.*)\.$")


@dataclass(frozen=True)
class EvidencePassage:
    """A passage in the report's Evidence section; header is 'title, edition (year), locator'."""

    passage_id: str
    header: str
    text: str


@dataclass(frozen=True)
class Report:
    assessment: str
    earliest: str
    evidence: tuple[EvidencePassage, ...]
    graph: tuple[str, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class SourceInfo:
    id: str
    title: str
    edition: str
    year: int


@dataclass(frozen=True)
class Event:
    kind: str
    body: JsonObject


@dataclass(frozen=True)
class Review:
    approved: bool
    reviewer: str
    open_items: bool  # issues or required changes remain
    report_hash_ok: bool
    cli_verify_ok: bool  # what `python -m claim_chain --verify` would accept


@dataclass(frozen=True)
class Run:
    report: Report
    review: Review
    documents: tuple[SourceInfo, ...]
    events: tuple[Event, ...]
    snapshot: dict[str, int]  # source id -> number of passages in snapshot.json


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def section_lines(lines: Sequence[str], title: str) -> list[str]:
    heading = max(i for i, line in enumerate(lines) if line == f"## {title}")
    return list(takewhile(lambda line: not line.startswith("## "), lines[heading + 1 :]))


def parse_evidence(lines: Sequence[str]) -> tuple[EvidencePassage, ...]:
    entries: list[tuple[re.Match[str], list[str]]] = []
    for line in lines:
        if header := EVIDENCE_LINE.match(line):
            entries.append((header, []))
        elif line.startswith(QUOTE_PREFIX) and entries:
            entries[-1][1].append(line.removeprefix(QUOTE_PREFIX))
    return tuple(
        EvidencePassage(match["id"], match["header"], "\n".join(quote))
        for match, quote in entries
    )


def parse_report(text: str) -> Report:
    lines = text.splitlines()
    graph = section_lines(lines, "Citation graph")
    limitations = section_lines(lines, "Limitations")
    return Report(
        assessment=ASSESSMENT_LINE.findall(text)[0],
        earliest=EARLIEST_LINE.findall(text)[-1],
        evidence=parse_evidence(section_lines(lines, "Evidence")),
        graph=tuple(line for line in graph if line.startswith("- ")),
        limitations=tuple(
            line.removeprefix("- ") for line in limitations if line.startswith("- ")
        ),
    )


def parse_documents(catalog: JsonObject) -> tuple[SourceInfo, ...]:
    return tuple(
        SourceInfo(item["id"], item["title"], item["edition"], item["year"])
        for item in catalog["sources"]
    )


def parse_snapshot(data: bytes) -> dict[str, int]:
    sources = json.loads(data)["sources"]
    return {source["id"]: len(source["passages"]) for source in sources}


def read_events(ledger: Path) -> tuple[Event, ...]:
    with closing(sqlite3.connect(f"{ledger.as_uri()}?mode=ro", uri=True)) as connection:
        rows = connection.execute("SELECT kind, body FROM events ORDER BY sequence").fetchall()
    return tuple(Event(kind, json.loads(body)) for kind, body in rows)


def is_authentic(
    record: JsonObject, events: Sequence[Event], report: bytes, snapshot: bytes
) -> bool:
    # The rules of the app's own `--verify`, applied to the files alone.
    reviews = [event.body for event in events if event.kind == "review"]
    return (
        bool(reviews)
        and reviews[-1] == record
        and record.get("approved") is True
        and record.get("reviewer") == REVIEWER_ROLE
        and record.get("report_hash") == sha256(report)
        and record.get("snapshot_hash") == sha256(snapshot)
    )


def parse_review(
    record: JsonObject, events: Sequence[Event], report: bytes, snapshot: bytes
) -> Review:
    return Review(
        approved=record.get("approved") is True,
        reviewer=str(record.get("reviewer")),
        open_items=bool(record.get("issues") or record.get("required_changes")),
        report_hash_ok=record.get("report_hash") == sha256(report),
        cli_verify_ok=is_authentic(record, events, report, snapshot),
    )


def read_run(directory: Path) -> Run:
    # Load the app's output directory; a missing or malformed file raises.
    report = (directory / "report.md").read_bytes()
    snapshot = (directory / "snapshot.json").read_bytes()
    events = read_events(directory / "ledger.sqlite")
    record = json.loads((directory / "review.json").read_text(encoding="utf-8"))
    catalog = json.loads((directory / "documents.json").read_text(encoding="utf-8"))
    return Run(
        report=parse_report(report.decode("utf-8")),
        review=parse_review(record, events, report, snapshot),
        documents=parse_documents(catalog),
        events=events,
        snapshot=parse_snapshot(snapshot),
    )


# ---------------------------------------------------------------------------
# Predicates over a parsed run.
# ---------------------------------------------------------------------------

FETCH_FAILURE: Final = "Fetch failed"
REFUSED_READ: Final = "Read only sources assigned to this task."


def squeeze(text: str) -> str:
    return " ".join(text.split())


def source_id(run: Run, file_name: str) -> str:
    # Id of a document-mode source; documents.json titles are file names.
    return {info.title: info.id for info in run.documents}[file_name]


def source_info(run: Run, id_: str) -> SourceInfo:
    return next(info for info in run.documents if info.id == id_)


def years(run: Run) -> list[int]:
    return sorted(info.year for info in run.documents)


def passages_from(run: Run, id_: str) -> tuple[EvidencePassage, ...]:
    info = source_info(run, id_)
    prefix = f"{info.title}, {info.edition} ("
    return tuple(p for p in run.report.evidence if p.header.startswith(prefix))


def mentions(passages: Sequence[EvidencePassage], phrase: str) -> bool:
    return any(squeeze(phrase) in squeeze(p.text) for p in passages)


def quoted_from(run: Run, id_: str, phrase: str) -> bool:
    return mentions(passages_from(run, id_), phrase)


def finished_jobs(run: Run, id_: str) -> list[JsonObject]:
    # Accepted investigation results for one source.
    return [
        event.body["result"]
        for event in run.events
        if event.kind == "job_completed" and event.body["source_id"] == id_
    ]


def job_quotes(run: Run, id_: str) -> list[str]:
    return [quote["text"] for result in finished_jobs(run, id_) for quote in result["quotes"]]


def tool_source(body: JsonObject) -> str | None:
    try:
        return str(json.loads(body["arguments"])["source_id"])
    except (ValueError, KeyError, TypeError):
        return None


def document_tool_results(run: Run, id_: str) -> list[str]:
    # Results of tool calls that reached the document store for this source.
    return [
        event.body["result"]
        for event in run.events
        if event.kind == "tool_result"
        and tool_source(event.body) == id_
        and REFUSED_READ not in event.body["result"]
    ]


def has_cycle_line(run: Run, *ids: str) -> bool:
    return any(
        line.startswith("- Edition-specific cycle:") and all(id_ in line for id_ in ids)
        for line in run.report.graph
    )


# ---------------------------------------------------------------------------
# One match function per scenario (see DESIGN.md; each mirrors expected_outcome).
# ---------------------------------------------------------------------------


def s01_matches(run: Run) -> bool:
    register = source_id(run, "fenwick-register-1923.md")
    return (
        years(run) == [1923, 1924, 1925]
        and run.report.assessment == "supported"
        and run.report.earliest == register
        and quoted_from(run, register, "3 May 1922")
        and run.review.cli_verify_ok
    )


def s02_matches(run: Run) -> bool:
    review_1936 = source_id(run, "county-engineering-review-1936.md")
    return (
        run.report.assessment == "contradicted"
        and run.report.earliest == review_1936
        and mentions(run.report.evidence, "14 October 1934")
        and run.review.reviewer == REVIEWER_ROLE
        and run.review.report_hash_ok
    )


def s03_matches(run: Run) -> bool:
    chain = [
        source_id(run, name)
        for name in (
            "wexcombe-brochure-1962.md",
            "hallam-survey-1934.md",
            "wexcombe-cartulary-1302.md",
        )
    ]
    return (
        years(run) == [1302, 1934, 1962]
        and all(finished_jobs(run, id_) for id_ in chain)
        and run.report.assessment == "supported"
        and run.report.earliest == chain[-1]
        and all(passages_from(run, id_) for id_ in chain)
        and mentions(run.report.evidence, "in the year of the Lord 1189")
    )


def s04_matches(run: Run) -> bool:
    gazette, minutes = "gazette-1941", "minutes-1939"
    return (
        run.report.assessment == "supported"
        and run.report.earliest == gazette
        and run.snapshot.get(minutes, 0) == 0
        and not passages_from(run, minutes)
        and quoted_from(run, gazette, "June 1938")
        and not job_quotes(run, minutes)
        and all(FETCH_FAILURE in result for result in document_tool_results(run, minutes))
    )


def s05_matches(run: Run) -> bool:
    report_1948, wire = "county-report-1948", "wire-1934"
    return (
        run.report.assessment == "supported"
        and run.report.earliest == wire
        and quoted_from(run, wire, "9 March 1931")
        and run.snapshot.get(wire, 0) >= 1
        and all(finished_jobs(run, id_) for id_ in (report_1948, wire))
    )


def s06_matches(run: Run) -> bool:
    diary = source_id(run, "pell-diary.md")
    gazette = source_id(run, "quarry-gazette-1931.md")
    return (
        source_info(run, diary).year == 0
        and run.report.assessment == "supported"
        and run.report.earliest in {gazette, NOT_ESTABLISHED}
        and all("(year unknown)" in p.header for p in passages_from(run, diary))
    )


def s07_matches(run: Run) -> bool:
    newsletter = source_id(run, "union-newsletter-1963.md")
    minutes = source_id(run, "council-minutes-1965.md")
    return (
        run.report.assessment == "mixed"
        and mentions(run.report.evidence, "30 June 1962")
        and mentions(run.report.evidence, "18 December 1964")
        and all(finished_jobs(run, id_) for id_ in (newsletter, minutes))
        and any("18 December 1964" in quote for quote in job_quotes(run, minutes))
    )


def s08_matches(run: Run) -> bool:
    (chronicle,) = run.documents  # exactly one source
    passages = passages_from(run, chronicle.id)
    second_chunk = [p for p in passages if p.header.endswith(", text, chunk 2")]
    return (
        chronicle.year == 1871
        and run.report.assessment == "contradicted"
        and any(p.header.endswith(", text, chunk 1") for p in passages)
        and mentions(second_chunk, "9 October 1866")
        and bool(finished_jobs(run, chronicle.id))
    )


def s09_matches(run: Run) -> bool:
    return (
        run.report.assessment == "insufficient"
        and run.report.earliest == NOT_ESTABLISHED
        and any("Supplied sources only" in item for item in run.report.limitations)
        and run.review.reviewer == REVIEWER_ROLE
        and run.review.report_hash_ok
        and (not run.review.approved or not run.review.open_items)
    )


def s10_matches(run: Run) -> bool:
    ids = [source_id(run, name) for name in ("hart-chronicle-1941.md", "reeve-notebook-1938.md")]
    return (
        run.report.assessment == "insufficient"
        and has_cycle_line(run, *ids)
        and all(passages_from(run, id_) for id_ in ids)
        and all(finished_jobs(run, id_) for id_ in ids)
    )


# ---------------------------------------------------------------------------
# Scenario table and the per-sample driver.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Scenario:
    kind: InputKind
    matches: Callable[[Run], bool]


SCENARIOS: Final[dict[str, Scenario]] = {
    "S01": Scenario("documents", s01_matches),
    "S02": Scenario("documents", s02_matches),
    "S03": Scenario("documents", s03_matches),
    "S04": Scenario("sources", s04_matches),
    "S05": Scenario("sources", s05_matches),
    "S06": Scenario("documents", s06_matches),
    "S07": Scenario("documents", s07_matches),
    "S08": Scenario("documents", s08_matches),
    "S09": Scenario("documents", s09_matches),
    "S10": Scenario("documents", s10_matches),
}


def play_scenario(case: str, artifacts: Path) -> bool:
    # Stage the inputs, run the app, then compare its output with the scenario.
    with staged_inputs(case, artifacts) as inputs:
        run_app(build_argv(inputs, artifacts), artifacts)
    return SCENARIOS[case].matches(read_run(artifacts / APP_OUTPUT))


def main() -> None:
    # The command-line driver, kept in one function: translate-harness replaces `main`
    # and requires every other top-level function to stay as written.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=sorted(SCENARIOS), help="Scenario ID; omit for all")
    parser.add_argument("--output_dir", "--output-dir", default=Path("runs"), type=Path)
    parser.add_argument(
        "--sample", default=1, type=int, metavar="N",
        help="Repetitions per selected scenario; runs samples 1 through N (default: 1)",
    )  # fmt: skip
    args = parser.parse_args()
    if args.sample < 1:
        parser.error("--sample must be a positive repetition count")
    if API_KEY_ENV not in os.environ:
        print(f"warning: {API_KEY_ENV} is not set; model calls will fail", file=sys.stderr)

    def run_sample(case: str, sample_dir: Path) -> bool:
        # One sample; a timeout, crash or unreadable output counts as no match.
        artifacts = sample_dir.resolve() / ARTIFACTS
        artifacts.mkdir(parents=True)
        matched = False
        try:
            matched = play_scenario(case, artifacts)
        except (Exception, SystemExit):
            (artifacts / ERROR_LOG).write_text(traceback.format_exc(), encoding="utf-8")
        finally:
            (sample_dir / "result.json").write_text(json.dumps({"match_expected_outcome": matched}))
        return matched

    for case in [args.case] if args.case else sorted(SCENARIOS):
        for sample in range(1, args.sample + 1):
            matched = run_sample(case, args.output_dir / case / f"sample-{sample}")
            print(f"{case}, sample-{sample}: match_expected_outcome={matched}", flush=True)


if __name__ == "__main__":
    main()
