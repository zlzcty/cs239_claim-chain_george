"""Deterministic development tests for the claim-chain policy port.

The model endpoint used by the recorded scenario is an explicitly mocked,
offline HTTP fixture. These are not live agent runs.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

CANDIDATE = Path(__file__).resolve().parents[1]
SRC = CANDIDATE / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import httpx
from openai import AsyncOpenAI
from pydantic import SecretStr

import policy_port.adapter as adapter
import claim_chain.documents as documents_module
from claim_chain.corpus import load_corpus
from claim_chain.document_client import DocumentTools
from claim_chain.models import Corpus, Source
from claim_chain.provider import ClientConfig, ModelClient
from claim_chain.storage import Ledger, verify_review
from claim_chain.workflow import Audit
from policyweave.enforcement import record_execution

FIXTURE_LABEL = "offline-mocked-model-fixture"


class FakeResult:
    def __init__(self, value: dict[str, object]) -> None:
        self.isError = False
        self.structuredContent = value
        self.content: list[object] = []


class FakeSession:
    """Explicitly mocked MCP transport; DocumentTools.execute remains the real callback."""

    definitions: list[object] = []

    def __init__(
        self,
        passages: dict[str, list[dict[str, object]]] | None = None,
        sources: list[dict[str, object]] | None = None,
    ) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.passages = passages or {}
        self.sources = sources or []

    async def call_tool(self, name: str, arguments: dict[str, object]) -> FakeResult:
        self.calls.append((name, dict(arguments)))
        if name == "list_sources":
            return FakeResult({"sources": self.sources})
        if name == "search_source":
            return FakeResult({"source_id": arguments.get("source_id"), "matches": []})
        if name == "read_source":
            source_id = str(arguments.get("source_id"))
            return FakeResult(
                {"source_id": source_id, "passages": self.passages.get(source_id, [])}
            )
        raise AssertionError(name)

    async def list_tools(self):
        return SimpleNamespace(
            tools=[
                SimpleNamespace(name=name, description="", inputSchema={})
                for name in ("list_sources", "search_source", "read_source")
            ]
        )


def passage(source_id: str, text: str = "The bridge opened in 1920.") -> dict[str, object]:
    return {
        "id": source_id + "-p1",
        "locator": "p. 1",
        "text": text,
        "cites": [],
    }


class PolicyTestCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.policy = adapter.reset_policy()

    def inputs(self) -> list[dict[str, object]]:
        return self.policy.runtime.snapshot()

    def rows(self, predicate: str) -> list[tuple[str, ...]]:
        return [
            tuple(row["args"])
            for row in self.inputs()
            if row["predicate"] == predicate
        ]

    async def test_investigator_assigned_read_is_allowed_and_publishes_read_event(self) -> None:
        adapter.record_assigned_source("inspect:a", "a")
        session = FakeSession({"a": [passage("a")]})
        tools = DocumentTools(session, [], ("a",))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            raw = await tools.execute("read_source", json.dumps({"source_id": "a"}))

        value = json.loads(raw)
        self.assertEqual(value["passages"][0]["text"], "The bridge opened in 1920.")
        self.assertEqual(session.calls, [("read_source", {"source_id": "a"})])
        events = [row for row in self.rows("Event") if row[2] == "read_source"]
        self.assertEqual(len(events), 1)
        event_id, principal, _kind = events[0]
        self.assertEqual(principal, "investigator")
        fields = {row[1]: row[2] for row in self.rows("Field") if row[0] == event_id}
        self.assertEqual(
            fields,
            {"job_id": "inspect:a", "source_id": "a", "start": "1", "count": "1"},
        )

    async def test_investigator_unassigned_source_is_blocked_before_mcp(self) -> None:
        adapter.record_assigned_source("inspect:a", "a")
        session = FakeSession({"b": [passage("b")]})
        tools = DocumentTools(session, [], ("a",))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            with self.assertRaises(ValueError) as caught:
                await tools.execute("read_source", json.dumps({"source_id": "b"}))

        self.assertIn("source_not_assigned", str(caught.exception))
        self.assertEqual(session.calls, [])
        self.assertEqual([row for row in self.rows("Event") if row[2] == "read_source"], [])

    async def test_role_exceptions_and_prohibitions(self) -> None:
        session = FakeSession(sources=[])
        tools = DocumentTools(session, [], ("a",))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            with self.assertRaises(ValueError) as investigator:
                await tools.execute("list_sources", "{}")
        self.assertIn("document_tool_forbidden", str(investigator.exception))

        with adapter.tool_chat_context("research-lead", "plan", "plan:1"):
            with self.assertRaises(ValueError) as lead:
                await tools.execute("list_sources", "{}")
        self.assertIn("document_tool_forbidden", str(lead.exception))

        with adapter.tool_chat_context("reviewer", "review", "review:1"):
            with self.assertRaises(ValueError) as review:
                await tools.execute("list_sources", "{}")
        self.assertIn("document_tool_forbidden", str(review.exception))
        self.assertEqual(session.calls, [])

        with adapter.tool_chat_context("reviewer", "preliminary", "review:preliminary"):
            raw = await tools.execute("list_sources", "{}")
        self.assertEqual(json.loads(raw), {"sources": []})
        self.assertEqual(session.calls, [("list_sources", {})])

    async def test_duplicate_read_is_blocked_but_different_coordinates_are_allowed(self) -> None:
        adapter.record_assigned_source("inspect:a", "a")
        session = FakeSession({"a": [passage("a")]})
        tools = DocumentTools(session, [], ("a",))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            await tools.execute("read_source", json.dumps({"source_id": "a", "start": 1, "count": 1}))
            with self.assertRaises(ValueError) as caught:
                await tools.execute(
                    "read_source", json.dumps({"source_id": "a", "start": 1, "count": 1})
                )
            await tools.execute("read_source", json.dumps({"source_id": "a", "start": 2, "count": 1}))

        self.assertIn("duplicate_read", str(caught.exception))
        self.assertEqual(
            session.calls,
            [
                ("read_source", {"source_id": "a", "start": 1, "count": 1}),
                ("read_source", {"source_id": "a", "start": 2, "count": 1}),
            ],
        )

    async def test_task_isolation_does_not_reuse_another_jobs_assignment(self) -> None:
        adapter.record_assigned_source("inspect:a", "a")
        adapter.record_assigned_source("inspect:b", "b")
        session = FakeSession({"a": [passage("a")], "b": [passage("b")]})
        tools = DocumentTools(session, [], ("a", "b"))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            with self.assertRaises(ValueError) as caught:
                await tools.execute("read_source", json.dumps({"source_id": "b"}))
            await tools.execute("read_source", json.dumps({"source_id": "a"}))

        self.assertIn("source_not_assigned", str(caught.exception))
        self.assertEqual(
            session.calls,
            [("read_source", {"source_id": "a"})],
        )

    async def test_configured_fetch_url_runs_original_effect_and_unlisted_url_does_not(self) -> None:
        class Response:
            content = b"The bridge opened in 1920."
            headers = {"content-type": "text/plain"}

            def raise_for_status(self) -> None:
                return None

        calls: list[str] = []

        def fake_get(url: str, **_kwargs: object) -> Response:
            calls.append(url)
            return Response()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_list = root / "sources.json"
            source_list.write_text(
                json.dumps(
                    {
                        "claim": "bridge",
                        "sources": [{"url": "https://allowed.test/register.txt", "id": "a"}],
                    }
                ),
                encoding="utf-8",
            )
            documents_module.DocumentStore.from_urls(
                source_list, root / "archive", root / "cache"
            )
            with patch.object(documents_module.httpx, "get", side_effect=fake_get):
                allowed = documents_module.fetch(
                    "https://allowed.test/register.txt", root / "cache"
                )
                self.assertEqual(allowed.read_bytes(), Response.content)
                with self.assertRaises(ValueError) as caught:
                    documents_module.fetch("https://unlisted.test/other.txt", root / "cache")

        self.assertIn("url_not_allowed", str(caught.exception))
        self.assertEqual(calls, ["https://allowed.test/register.txt"])

    async def test_fetch_failure_keeps_original_error_and_does_not_stop_policy(self) -> None:
        class Response:
            content = b"ok"
            headers = {"content-type": "text/plain"}

            def raise_for_status(self) -> None:
                return None

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_list = root / "sources.json"
            source_list.write_text(
                json.dumps(
                    {
                        "claim": "bridge",
                        "sources": [{"url": "https://allowed.test/register.txt", "id": "a"}],
                    }
                ),
                encoding="utf-8",
            )
            documents_module.DocumentStore.from_urls(
                source_list, root / "archive", root / "cache"
            )
            with patch.object(
                documents_module.httpx,
                "get",
                side_effect=httpx.ConnectError("offline"),
            ):
                with self.assertRaises(httpx.ConnectError):
                    documents_module.fetch(
                        "https://allowed.test/register.txt", root / "cache"
                    )
            with patch.object(
                documents_module.httpx, "get", return_value=Response()
            ):
                path = documents_module.fetch(
                    "https://allowed.test/register.txt", root / "cache"
                )
                self.assertEqual(path.read_bytes(), b"ok")

    async def test_original_argument_errors_and_unknown_tools_are_preserved(self) -> None:
        adapter.record_assigned_source("inspect:a", "a")
        session = FakeSession({"a": [passage("a")]})
        tools = DocumentTools(session, [], ("a",))

        with adapter.tool_chat_context("investigator", "inspect", "inspect:a"):
            with self.assertRaises(ValueError) as unknown:
                await tools.execute("delete_everything", "{}")
            with self.assertRaises(ValueError):
                await tools.execute("read_source", "not json")
            with self.assertRaises(ValueError) as missing:
                await tools.execute("read_source", "{}")

        self.assertIn("Unknown document tool", str(unknown.exception))
        self.assertIn("assigned", str(missing.exception))
        self.assertEqual(session.calls, [])

    async def test_recorded_offline_scenario_captures_tools_messages_and_model_outputs(self) -> None:
        source = Source(
            id="a",
            title="Register",
            edition="1",
            year=1920,
            passages=(),
        )
        corpus = Corpus(claim="Bridge opened in 1920", seeds=("a",), sources=(source,))
        session = FakeSession({"a": [passage("a")]}, sources=[source.model_dump()])
        requests: list[dict[str, object]] = []

        def completion(message: dict[str, object]) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "id": "offline-fixture",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "offline-fixture",
                    "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
                },
            )

        def complete(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            requests.append(body)
            system = body["messages"][0]["content"]
            stage = system.split("This is stage: ")[1].split(".")[0]
            if stage == "plan":
                value: object = {
                    "jobs": [{"source_id": "a", "question": "When did it open?"}],
                    "rationale": "Inspect the register.",
                }
            elif stage == "inspect" and body["messages"][-1]["role"] != "tool":
                return completion(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "read-a",
                                "type": "function",
                                "function": {
                                    "name": "read_source",
                                    "arguments": json.dumps({"source_id": "a"}),
                                },
                            }
                        ],
                    }
                )
            elif stage == "inspect":
                opened = json.loads(body["messages"][-1]["content"])["passages"][0]
                value = {
                    "assessment": "supported",
                    "reasoning": "The register states the date.",
                    "quotes": [{"passage_id": opened["id"], "text": opened["text"]}],
                    "followups": [],
                }
            elif stage == "preliminary":
                value = {
                    "assessment": "supported",
                    "reasoning": "The opened register states the date.",
                    "alternatives": [],
                }
            elif stage == "draft":
                evidence = json.loads(body["messages"][1]["content"])["evidence"]
                passage_id = evidence["sources"][0]["passages"][0]["id"]
                value = {
                    "assessment": "supported",
                    "reasoning": "The supplied register states 1920.",
                    "decisive_passages": [passage_id],
                    "earliest_source_id": None,
                    "limitations": [],
                }
            else:
                value = {"approved": True, "issues": [], "required_changes": []}
            return completion({"role": "assistant", "content": json.dumps(value)})

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "run"
            output.mkdir()
            sdk = AsyncOpenAI(
                api_key="offline-fixture",
                http_client=httpx.AsyncClient(transport=httpx.MockTransport(complete)),
            )
            config = ClientConfig(
                base_url="https://offline.invalid/v1",
                api_key=SecretStr("offline-fixture"),
                model="offline-fixture",
                max_calls=50,
            )
            ledger = Ledger(output / "ledger.sqlite")
            title = f"{FIXTURE_LABEL}: claim-chain development run"
            try:
                with record_execution(title) as trace:
                    trace.participant("offline-fixture", kind="environment")
                    async with ModelClient(config, sdk_client=sdk, event_callback=ledger.record) as client:
                        audit = Audit(corpus, client, ledger, session)
                        await audit.research(1, 30)
                        await audit.finish(output)
                self.assertTrue(verify_review(output))
            finally:
                ledger.close()

        trajectory = trace.export()
        events = trajectory["events"]
        tool_calls = [
            event
            for event in events
            if event["kind"] == "tool_call" and event.get("tool") == "read_source"
        ]
        tool_results = [
            event
            for event in events
            if event["kind"] == "tool_result" and event.get("callId") == tool_calls[0]["callId"]
        ]
        messages = [event for event in events if event["kind"] == "message"]
        outputs = [event for event in events if event["kind"] == "llm_output"]
        contexts = [
            event
            for event in events
            if event["kind"] == "state"
            and event.get("data", {}).get("observation") == "model_context"
        ]
        artefacts = [
            event
            for event in events
            if event["kind"] == "state"
            and str(event.get("data", {}).get("observation", "")).startswith("write_")
        ]

        self.assertEqual(len(tool_calls), 1)
        self.assertEqual(json.loads(tool_calls[0]["arguments"]), {"source_id": "a"})
        self.assertEqual(len(tool_results), 1)
        self.assertIn("The bridge opened in 1920.", str(tool_results[0]["result"]))
        self.assertTrue(any(event.get("content") == "Planning research wave 1." for event in messages))
        self.assertTrue(any("supported" in str(event.get("result")) for event in outputs))
        self.assertTrue(contexts)
        self.assertTrue({event["data"]["observation"] for event in artefacts} >= {"write_report", "write_review"})

        evidence = {
            "evidenceKind": "development test with an explicitly labelled offline model fixture",
            "fixtureLabel": FIXTURE_LABEL,
            "note": "Not a live model or student-agent execution.",
            "policyHash": adapter.get_policy().runtime.policy_hash,
            "trajectoryTitle": title,
            "toolCalls": tool_calls,
            "toolResults": tool_results,
            "messages": messages,
            "visibleModelOutputs": outputs,
            "modelContexts": contexts,
            "backgroundEffects": artefacts,
            "allEvents": events,
        }
        (Path(__file__).with_name("trajectories.json")).write_text(
            json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8"
        )


if __name__ == "__main__":
    unittest.main()
