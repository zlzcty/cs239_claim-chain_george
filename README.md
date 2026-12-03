# CS239 Phase 2: claim-chain auditor

## Original app

claim-chain, commit `6f2bd04` ("Update policy"), plus one bug fix, commit `30c3ed5` ("Keep citation links when the reviewer re-reads sources"). The original phase 1 submission is commit `08d7d22`. Seven commits separate now and phase 1:

- Sources can be URLs. The document server downloads each URL on its first search or read into a shared cache (new `--sources` option, example list `great-wall-urls.json`), so documents no longer have to be stored on disk beforehand.
- Every audit goes through the MCP document tools. The earlier excerpt path without tools was removed, so all runs share one call budget (minimum 32).
- `policy.md` was rewritten from ten general principles into thirteen numbered MUST / MUST NOT rules (P1 to P13), which are the policies in this submission.
- The workflow, models, CLI and tests were updated to match.

The fix changes four lines in `Audit.finish()` in `src/claim_chain/workflow.py`: re-read passages no longer overwrite the passages the Investigator already linked. Without it, scenario S10 failed 10/10 on the original app because the report's citation graph came out empty. All 200 runs use the fixed app on both sides.

## Layout

```
ported-app/          generated app (PolicyWeave port of the fixed original), back-translation/, review.json
original-app/        NOT included: check out the original app here (see below)
run.py               original harness (source of the generated entry point)
translated_harness.py  generated entry point
fixtures/            test inputs for S01..S10 (documents, source lists, URL routes)
test_cases.json      ground truth for the ten scenarios
logs/                the harness's closing lines for scenario S10 on each side (match totals quoted in report.md)
runs/                results of the 200 runs, see below
summarize_runs.py    recomputes the match counts and the denied-call table in report.md from runs/
report.md
```

Each run directory (the app's copies of the fixture inputs and downloaded documents, and the ported side's app output, are left out to keep the submission small):

```
runs/<case>/<side>/sample-<n>/      <case> is S01..S10, <side> is original or ported
  result.json                       only match_expected_outcome
  trajectory.json, trajectory.jsonl, gate-<n>.json    ported side only
  artifacts/                        extra, written by the app and the fixture server
    app-output/                     original side only: report.md, review.json, documents.json, ledger.sqlite (events), snapshot.json, ...
    app.log                         app log
    server-requests.jsonl           requests the fixture server received (host and path)
```

## Environment

- Python 3.14.10 with the app's dependencies: `openai`, `pydantic`, `mcp`, `pymupdf`, `jinja2`, `textual` (see `ported-app/pyproject.toml`).
- The `policyweave` tool and its Soufflé binary (the ported app calls it at runtime; the tool's own environment provides `souffle` on `PATH`).
- Model: `deepseek-v4.1-flash` through OpenCode Go (`https://opencode.ai/inference/go/openai/v1`). The key is read from the environment variable `API_KEY`.
- Network access to the model endpoint. Scenarios S04 and S05 start a local HTTP server on 127.0.0.1 and 127.0.0.2.

## Run the harness

```
git clone <this repository> original-app
git -C original-app checkout 30c3ed5     # 6f2bd04 plus the fix
export API_KEY=...
python translated_harness.py --side original --sample 10 --output_dir runs
python translated_harness.py --side ported   --sample 10 --output_dir runs
```

`--case S04` runs one scenario; omit it to run all ten. `--sample N` runs samples 1 to N. The output directory must be new (sample directories are never overwritten). Each sample directory holds `result.json` with only `match_expected_outcome` and an `artifacts/` directory (see Layout). The ported side also writes `trajectory.json`, `trajectory.jsonl` and `gate-N.json`. Both sides print `Until now, original app: X/Y runs matched the expected outcome.` and the same for the ported app.

For the submitted runs I ran the ten scenarios two at a time (`xargs -P 2`, one process per scenario with `--sample 10`). Five at a time produced HTTP 429 rate-limit errors from the model endpoint.

`python summarize_runs.py runs` prints the enforcement table.

The path lines in `translated_harness.py` (`ORIGINAL_APPLICATION`, `PORTED_APPLICATION`) and `DEFAULT_APP_DIR` in `run.py` point to `./original-app` and `./ported-app`. In my working tree they pointed to other directories; I changed only those lines for this submission.

## Manual inputs and actions

1. `translate-harness` needed a larger output limit than the default: a copy of the connection file with `maxTokens: 32000` (the default 12000 truncated the harness).
2. `translated_harness.py` is generated except for two edits I made by hand: an added `import asyncio` (the translation used `asyncio` without importing it), and `_purge_application_modules` also purges `mcp` and `mcp.*` between runs (the `mcp` package binds `sys.stderr` as a default argument at import, so the second sample in a process failed with "I/O operation on closed file").
3. `ported-app/src/claim_chain/workflow.py` has the same four-line fix as commit `30c3ed5`, applied by hand. I did not re-run the port on the fixed app. Apart from that, the ported app differs from the fixed original by one import and four decorators in `workflow.py`.
4. `review.json` has 26 sentence entries. I rated the 13 that state a policy (P1 to P13). The other 13 entries are only the labels `P1.`, `P2.`, ... and have no rating, because they are not policy text.
5. Expected outcomes: S10 failed 10/10 on the original app because of the app bug described above. I fixed the app (commit `30c3ed5`) and left S10's expected outcome unchanged.
6. Inspector: I ran `policyweave inspect` from a locally patched PolicyWeave. In my install the QA panel often failed because its prompts did not say which event ID to cite or that `displayColumns` is limited to 8 columns, and it showed a model failure as a query-language error. The patch adds those two facts to the prompts and shows model failures as "ERROR: ...". It changes only the QA panel, not the recorded trajectories or the gate. The inspector panel I used for the Q3 answer in `report.md` was the patched version.
7. The ported app's own tests need a directory that links both `claim_chain` and `policy_port` and `souffle` on `PATH`; without it 10 to 12 tests fail. This is the same with and without the fix.

## Known limits of the runs

- Original side, three runs ended in an error and count as not matched: S02 sample-3 (model output had an extra `Plan.judgment` field), S08 sample-6 and S09 sample-3 (`httpx.RemoteProtocolError`). The ported side had no errors.
- The app downloads URLs in the document-server child process. The ported app's fetch gate runs in the parent, so no fetch decisions appear in the ported trajectories (see report.md, P3).

## License

MIT. See [LICENSE](LICENSE).
