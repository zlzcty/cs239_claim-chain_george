"""Policy adapters and observation hooks for claim-chain.

The adapter only projects actual application values, records real observations,
and maps a native refusal back into the application's existing exception path.
Authorization rules and role/ownership conditions remain in rules.dl.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial, wraps
from pathlib import Path
from typing import Any, Iterator, cast

import httpx
from policyweave.enforcement.telemetry import current_trace

from .binding import make_policy

_ROLE_KINDS = {
    "research-lead": "agent",
    "investigator": "agent",
    "reviewer": "agent",
    "Lead": "agent",
    "Investigator": "agent",
    "Reviewer": "agent",
    "Queue": "environment",
    "source-loader": "environment",
    "audit-runner": "environment",
    "document-store": "tool",
    "operator": "user",
}

_TOOL_CONTEXT: ContextVar[tuple[str, str, str] | None] = ContextVar(
    "claim_chain_tool_context", default=None
)
_POLICY_LOCK = threading.Lock()
_ACTIVE_POLICY = None

_SAFE_REASON_CODES = {
    "fetch": {"url_not_allowed"},
    "list_sources": {"document_tool_forbidden"},
    "search_source": {"document_tool_forbidden", "source_not_assigned"},
    "read_source": {
        "document_tool_forbidden",
        "source_not_assigned",
        "duplicate_read",
    },
}


def _refusal(tool_name: str, feedback: dict[str, object]) -> None:
    """Project caller-safe refusal evidence into the existing ValueError path.

    The original document dispatcher raises ValueError for rejected calls and the
    provider serializes that exception into its ordinary tool-result error shape.
    Only reason codes known to be safe for this exact action are exposed. The
    exception type remains ValueError so the caller-visible failure shape is
    unchanged.
    """
    reason_type = str(feedback.get("reasonType", "no_explicit_allow"))
    raw_codes = feedback.get("reasonCodes", [])
    codes = [str(code) for code in raw_codes] if isinstance(raw_codes, list) else []
    safe = _SAFE_REASON_CODES.get(tool_name, set())
    exposed = [code for code in codes if code in safe]
    request_id = str(feedback.get("requestId", ""))
    if codes and len(exposed) != len(codes):
        exposed = []
    detail = ",".join(exposed)
    if reason_type == "explicit_deny":
        message = "Operation denied by policy"
    else:
        message = "Operation has no policy authorization"
    if detail:
        message += f" ({detail})"
    if request_id:
        message += f" [request {request_id}]"
    error = ValueError(message)
    error.policy_feedback = {
        "requestId": request_id,
        "decision": "blocked",
        "reasonType": reason_type,
        "reasonCodes": list(exposed),
    }
    raise error


def _policy_feedback(error: BaseException) -> dict[str, object] | None:
    feedback = getattr(error, "policy_feedback", None)
    return feedback if isinstance(feedback, dict) else None


class _FetchFailure:
    def __init__(self, error: Exception) -> None:
        self.error = error


def _completed(value: object) -> bool:
    return not isinstance(value, _FetchFailure)


def _record_result(context: dict[str, object], result: object) -> object:
    """Publish confirmed document-read observations in the guarded batch."""
    request = context["request"]
    if request["event"] == "read_source":
        policy = get_policy()
        parameters = request["parameters"]
        request_id = str(request["id"])
        policy.put("Event", request_id, str(request["principal"]), "read_source")
        policy.put("Field", request_id, "job_id", str(parameters["job_id"]))
        policy.put("Field", request_id, "source_id", str(parameters["source_id"]))
        policy.put("Field", request_id, "start", str(parameters["start"]))
        policy.put("Field", request_id, "count", str(parameters["count"]))
    return result


def new_policy(**options: object):
    """Construct one policy through the frozen host binding."""
    options.setdefault("refusal", _refusal)
    options.setdefault("after", _record_result)
    options.setdefault("completed", _completed)
    return make_policy(**options)


def get_policy():
    global _ACTIVE_POLICY
    with _POLICY_LOCK:
        if _ACTIVE_POLICY is None:
            _ACTIVE_POLICY = new_policy()
        return _ACTIVE_POLICY


def install_policy(policy: object) -> None:
    """Trusted test/host hook selecting the active policy scope."""
    global _ACTIVE_POLICY
    with _POLICY_LOCK:
        _ACTIVE_POLICY = policy


def reset_policy() -> object:
    """Install a fresh policy scope and return it."""
    policy = new_policy()
    install_policy(policy)
    return policy


def begin_run_scope() -> object:
    """Start the single-process application run with fresh retained observations."""
    return reset_policy()


@contextmanager
def tool_chat_context(role: str, stage: str, job_id: str) -> Iterator[None]:
    """Carry the actual active chat identity/stage to a document-tool dispatch."""
    token = _TOOL_CONTEXT.set((str(role), str(stage), str(job_id)))
    try:
        yield
    finally:
        _TOOL_CONTEXT.reset(token)


class _ContextToolSession:
    """Delegating ToolSession that supplies the active chat context."""

    def __init__(self, session: Any, role: str, stage: str, job_id: str) -> None:
        self._session = session
        self._role = str(role)
        self._stage = str(stage)
        self._job_id = str(job_id)

    @property
    def definitions(self):
        return self._session.definitions

    async def execute(self, name: str, arguments: str) -> str:
        with tool_chat_context(self._role, self._stage, self._job_id):
            return await self._session.execute(name, arguments)


def adapt_tool_session(session: Any, role: str, stage: str, job_id: str) -> Any:
    """Return a session that carries the real chat context into tool dispatch."""
    if session is None:
        return None
    return _ContextToolSession(session, role, stage, job_id)


def _argument_object(arguments: object) -> dict[str, object] | None:
    if not isinstance(arguments, str):
        return None
    try:
        value = json.loads(arguments)
    except (TypeError, ValueError):
        return None
    return cast(dict[str, object], value) if isinstance(value, dict) else None


def _integer(value: object, default: int) -> int | None:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _gate_arguments(name: str, arguments: object) -> tuple[dict[str, object] | None, str]:
    """Extract only the frozen policy-relevant call parameters."""
    context = _TOOL_CONTEXT.get()
    if context is None:
        return None, ""
    role, stage, job_id = context
    values = _argument_object(arguments)
    if values is None:
        return None, role
    if name == "list_sources":
        return {"stage": stage}, role
    source_id = values.get("source_id")
    if not isinstance(source_id, str) or not source_id:
        return None, role
    if name == "search_source":
        return {"source_id": source_id, "job_id": job_id, "stage": stage}, role
    if name == "read_source":
        start = _integer(values.get("start"), 1)
        count = _integer(values.get("count"), 1)
        if start is None or count is None:
            return None, role
        return {
            "source_id": source_id,
            "start": start,
            "count": count,
            "job_id": job_id,
            "stage": stage,
        }, role
    return None, role


def authorize_document_tool(function):
    """Additive wrapper around the unchanged DocumentTools.execute callback."""

    @wraps(function)
    async def checked(self, name: str, arguments: str) -> str:
        parameters, principal = _gate_arguments(name, arguments)
        if parameters is None:
            return await function(self, name, arguments)
        policy = get_policy()
        callback = partial(function, self, name, arguments)
        trace = current_trace()
        if trace is None:
            return await policy.acall(principal, name, parameters, callback)
        result: str | None = None
        error: BaseException | None = None
        with trace.operation(
            principal, name, arguments, source="claim_chain.DocumentTools.execute"
        ) as observation:
            try:
                result = await policy.acall(principal, name, parameters, callback)
            except BaseException as caught:
                if _policy_feedback(caught) is None:
                    raise
                observation.update(
                    value={"errorType": type(caught).__name__, "message": str(caught)},
                    outcome="blocked",
                )
                error = caught
            else:
                observation.update(value=result, outcome="applied")
        if error is not None:
            raise error
        return cast(str, result)

    return checked


def authorize_fetch(function):
    """Additive wrapper around the unchanged external fetch callback."""

    @wraps(function)
    def checked(url: str, cache):
        policy = get_policy()
        principal = "source-loader"
        arguments = {"url": str(url)}
        results: list[object] = []

        def guarded() -> object:
            try:
                value = function(url, cache)
            except (httpx.HTTPError, OSError, ValueError) as error:
                return _FetchFailure(error)
            results.append(value)
            return "applied"

        trace = current_trace()
        if trace is None:
            outcome = policy.call(principal, "fetch", arguments, guarded)
            if isinstance(outcome, _FetchFailure):
                raise outcome.error
            return results[0]

        result: object = None
        error: BaseException | None = None
        with trace.operation(
            principal, "fetch", str(url), source="claim_chain.documents.fetch"
        ) as observation:
            try:
                result = policy.call(principal, "fetch", arguments, guarded)
            except BaseException as caught:
                if _policy_feedback(caught) is None:
                    raise
                observation.update(
                    value={"errorType": type(caught).__name__, "message": str(caught)},
                    outcome="blocked",
                )
                error = caught
            else:
                if isinstance(result, _FetchFailure):
                    observation.update(
                        value={"errorType": type(result.error).__name__},
                        outcome="not_applied",
                    )
                    error = result.error
                else:
                    observation.update(value=str(results[0]), outcome="applied")
        if error is not None:
            raise error
        return results[0]

    return checked


def record_allowed_url(url: str) -> None:
    """Publish an actual configured SourceList URL as policy state."""
    get_policy().put("Field", "source-list", "allowed_url", str(url))


def record_assigned_source(job_id: str, source_id: str) -> None:
    """Publish the source admitted for an actual investigation job."""
    get_policy().put("Field", str(job_id), "assigned_source", str(source_id))


def record_source_list(function):
    """Publish actual configured URL entries after DocumentStore.from_urls succeeds."""

    @wraps(function)
    def checked(cls, path, archive, cache):
        store = function(cls, path, archive, cache)
        for entry in store._entries.values():
            url = entry.origin.get("url")
            if url is not None:
                record_allowed_url(str(url))
        return store

    return checked


def audit_scope(function):
    """Start a fresh retained-observation scope for an actual Audit instance."""

    @wraps(function)
    def checked(self, *args, **kwargs):
        begin_run_scope()
        return function(self, *args, **kwargs)

    return checked


def observe_admission(function):
    """Publish assigned sources only for the jobs the original admit path accepted."""

    @wraps(function)
    def checked(self, proposed, allowance):
        jobs = function(self, proposed, allowance)
        for job in jobs:
            record_assigned_source(job.job_id, job.source_id)
        return jobs

    return checked


def observe_app_message(function):
    """Record a real operator-visible progress send; no delivery is inferred."""

    @wraps(function)
    def checked(self, role: str, text: str):
        result = function(self, role, text)
        trace = current_trace()
        if trace is not None:
            _participant(trace, str(role))
            trace.participant("operator", kind="user")
            trace.message(str(role), ["operator"], str(text), phase="sent")
        return result

    return checked


def _artifact_observation(path: Path) -> dict[str, object]:
    content = path.read_bytes()
    return {
        "path": str(path),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def observe_finish(function):
    """Record actual final artifact state after the original finish path succeeds."""

    @wraps(function)
    async def checked(self, output: Path):
        result = await function(self, output)
        trace = current_trace()
        if trace is None:
            return result
        _participant(trace, "audit-runner")
        root = Path(output)
        for filename, observation in (
            ("snapshot.json", "write_snapshot"),
            ("preliminary.json", "write_preliminary"),
            ("report.md", "write_report"),
            ("review.json", "write_review"),
        ):
            path = root / filename
            if path.is_file():
                trace.event(
                    "state",
                    "audit-runner",
                    data={"observation": observation, **_artifact_observation(path)},
                )
        return result

    return checked


def bind_model_tools(function):
    """Pass the actual role/stage/job context into a real tool session callback."""

    @wraps(function)
    async def checked(*args, **kwargs):
        signature = inspect.signature(function)
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        tools = bound.arguments.get("tools")
        if tools is not None:
            bound.arguments["tools"] = adapt_tool_session(
                tools,
                str(bound.arguments.get("role", "model")),
                str(bound.arguments.get("stage", "")),
                str(bound.arguments.get("job_id", "")),
            )
        return await function(*bound.args, **bound.kwargs)

    return checked


def _data_id(prefix: str, value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return prefix + ":" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:32]


def _participant(trace, identifier: str) -> None:
    trace.participant(identifier, kind=_ROLE_KINDS.get(identifier, "agent"))


def _message_role(message: object) -> str:
    if isinstance(message, dict):
        role = message.get("role")
        if isinstance(role, str):
            return role
    return "unknown"


def _record_context(
    trace,
    actor: str,
    context_id: str,
    inputs: list[object],
    outputs: list[object],
) -> None:
    input_ids = [_data_id("model-input", item) for item in inputs]
    output_ids = [_data_id("model-output", item) for item in outputs]
    for item, data_id in zip(inputs, input_ids):
        role = _message_role(item)
        origin = (
            "claim-chain-prompt"
            if role == "system"
            else "claim-chain-payload"
            if role == "user"
            else "document-tool"
            if role == "tool"
            else actor
        )
        trace.source(origin, data_id)
    trace.context(actor, context_id, inputs=input_ids, outputs=output_ids, complete=True)


def _observe_model(text: object, context: dict[str, object], messages: object) -> None:
    trace = current_trace()
    if trace is None:
        return
    actor = str(context.get("role", "model"))
    _participant(trace, actor)
    stage = context.get("stage")
    trace.model_output(actor, text, stage=str(stage) if stage is not None else None)
    if isinstance(messages, list):
        _record_context(
            trace,
            actor,
            f"{actor}:{stage}:{context.get('job_id')}:call:{context.get('call')}",
            messages,
            [text],
        )


def observe_completion(function):
    """Observe a real non-tool completion result without changing it."""

    @wraps(function)
    async def checked(self, messages, context):
        result = await function(self, messages, context)
        if isinstance(result, tuple) and result:
            _observe_model(result[0], context, messages)
        return result

    return checked


def observe_tool_completion(function):
    """Observe visible assistant messages produced by the real tool loop."""

    @wraps(function)
    async def checked(
        self,
        messages,
        context,
        call_id,
        tools,
        call_limit,
        correction,
        previous_operations,
    ):
        seen = {id(item) for item in messages}
        result = await function(
            self,
            messages,
            context,
            call_id,
            tools,
            call_limit,
            correction,
            previous_operations,
        )
        trace = current_trace()
        if trace is None:
            return result
        actor = str(context.get("role", "model"))
        _participant(trace, actor)
        stage = context.get("stage")
        visible: list[dict[str, object]] = []
        for item in messages:
            if id(item) in seen or _message_role(item) != "assistant":
                continue
            value: dict[str, object] = {"content": item.get("content")}
            if item.get("tool_calls") is not None:
                value["toolCalls"] = item.get("tool_calls")
            visible.append(value)
            trace.model_output(actor, value, stage=str(stage) if stage is not None else None)
        final_call_id = result[3] if isinstance(result, tuple) and len(result) > 3 else call_id
        _record_context(
            trace,
            actor,
            f"{actor}:{stage}:{context.get('job_id')}:call:{final_call_id}",
            list(messages),
            visible,
        )
        return result

    return checked
