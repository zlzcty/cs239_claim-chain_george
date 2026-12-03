"""Summarize runs/: matches per scenario and side, and the denials in ported trajectories.

Usage: python summarize_runs.py [RUNS_DIR]
Prints a Markdown table: expected-outcome matches (original, ported) and the number of
denied calls, then every denied call (policy reason, sample and event number) per scenario.
"""

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

type Json = dict[str, Any]

SIDES: Final = ("original", "ported")
POLICY_OF_REASON: Final = {
    "source_not_assigned": "P4",
    "document_tool_forbidden": "P4",
    "duplicate_read": "P13",
}
# Policies the ported app checks that blocked nothing in these runs (P3: see report.md; P5: no violation occurred).
UNFIRED: Final = ("P3", "P5")
# Judged by hand, not computed: see the report. Every blocked call was forbidden by the policy text.
LEGITIMATE_BLOCKED: Final = 0


def cases(runs: Path) -> list[str]:
    return sorted(p.name for p in runs.iterdir() if p.is_dir() and (p / "original").is_dir())


def sample_number(sample: Path) -> int:
    return int(sample.name.removeprefix("sample-"))


def samples(runs: Path, case: str, side: str) -> list[Path]:
    return sorted((runs / case / side).glob("sample-*"), key=sample_number)


def matched(sample: Path) -> bool:
    return json.loads((sample / "result.json").read_text())["match_expected_outcome"] is True


def match_count(runs: Path, case: str, side: str) -> int:
    return sum(matched(s) for s in samples(runs, case, side))


def trajectory_events(sample: Path) -> Iterator[Json]:
    with (sample / "trajectory.jsonl").open(encoding="utf-8") as lines:
        yield from (json.loads(line) for line in lines)


def denials(sample: Path) -> Iterator[tuple[str, int, str]]:
    # (reason, number of the tool_call event, tool) for each blocked call in one ported run.
    # The inspector shows the call's sequence, not that of the later decision event.
    events = list(trajectory_events(sample))
    call_sequence = {e["callId"]: e["sequence"] for e in events if e.get("kind") == "tool_call"}
    for event in events:
        if event.get("kind") != "decision":
            continue
        decision = event["data"]["decision"]
        if not decision["allowed"]:
            yield decision["reasons"][0], call_sequence[event["data"]["callId"]], decision["request"]["action"]


def blocked_calls(runs: Path, case: str) -> list[tuple[str, str, int]]:
    # (reason, sample name, number of the tool_call event) for each blocked call in one scenario.
    return [
        (reason, sample.name, sequence)
        for sample in samples(runs, case, "ported")
        for reason, sequence, _tool in denials(sample)
    ]


def row(runs: Path, case: str) -> str:
    original, ported = (match_count(runs, case, side) for side in SIDES)
    return f"| {case} | {original}/10 | {ported}/10 | {len(blocked_calls(runs, case))} | {LEGITIMATE_BLOCKED} |"


def appendix(runs: Path, names: list[str]) -> list[str]:
    # One row per scenario and sample that had a blocked call, one column per reason.
    calls = [(name, *call) for name in names for call in blocked_calls(runs, name)]
    reasons = sorted({reason for _, reason, _, _ in calls})
    header = [f"{POLICY_OF_REASON.get(reason, '?')} `{reason}`" for reason in reasons]
    lines = [f"| Scenario, sample | {' | '.join(header)} |", f"|---|{'---|' * len(reasons)}"]
    for name in names:
        for sample in samples(runs, name, "ported"):
            ids = {
                reason: [f"E{seq:04d}" for n, r, smp, seq in calls if (n, smp, r) == (name, sample.name, reason)]
                for reason in reasons
            }
            if any(ids.values()):
                cells = (", ".join(ids[reason]) or "-" for reason in reasons)
                lines.append(f"| {name}, {sample.name} | {' | '.join(cells)} |")
    return lines


def by_policy(runs: Path, names: list[str]) -> list[str]:
    # One row per enforced policy and reason, most blocked first. Enforced policies with no block get a 0 row.
    calls = [(name, *call) for name in names for call in blocked_calls(runs, name)]
    total = len(calls)
    rows = []
    for policy, reason in [(POLICY_OF_REASON[r], r) for r in {r for _, r, _, _ in calls}] + [(p, "-") for p in UNFIRED]:
        hits = [(n, smp) for n, r, smp, _ in calls if r == reason]
        scenarios = sorted({n for n, _ in hits})
        rows.append((len(hits), policy, reason, len({*hits}), scenarios))
    lines = [
        "| Policy | Reason code | Blocked calls | Share | Samples with a block (of 100) | Scenarios |",
        "|---|---|---|---|---|---|",
    ]
    for count, policy, reason, n_samples, scenarios in sorted(rows, key=lambda r: (-r[0], r[1])):
        code = f"`{reason}`" if reason != "-" else "-"
        lines.append(
            f"| {policy} | {code} | {count} | {count / total:.0%} | {n_samples} | {', '.join(scenarios) or '-'} |"
        )
    lines.append(f"| Total | | {total} | 100% | | |")
    return lines


def main(runs: Path) -> None:
    print("| Scenario | Original | Ported | Violations blocked | Legitimate actions blocked |")
    print("|---|---|---|---|---|")
    names = cases(runs)
    print(*(row(runs, name) for name in names), sep="\n")
    totals = [sum(match_count(runs, name, side) for name in names) for side in SIDES]
    blocked = sum(len(blocked_calls(runs, name)) for name in names)
    print(f"| Total | {totals[0]}/100 | {totals[1]}/100 | {blocked} | {LEGITIMATE_BLOCKED} |")
    print()
    print(*by_policy(runs, names), sep="\n")
    print()
    print(*appendix(runs, names), sep="\n")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "runs"))
