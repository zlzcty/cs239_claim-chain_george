# Added enforcement

## Fetch URL allowlist

Records: On fetch, the adapter submits the URL argument with principal source-loader. The check reads allowed URL facts recorded only after the configured source list builds successfully, one per entry URL.

Rules: Allow fetch when at least one configured allowed URL exactly equals the submitted URL string; the principal is not constrained. Otherwise deny with url_not_allowed, including when no allowed URL fact exists.
Only a successfully built configured source list publishes these facts; directory and corpus stores publish none. Redirect targets followed after authorization are unchecked, comparison uses exact string equality without normalization, and URL facts have no freshness.
An allowed fetch's original request error remains an ordinary tool failure, not a policy refusal.

## Investigator assigned-source search and read

Records: On search_source or read_source, the chat context supplies role, stage, and job ID; the gate requires a non-empty source ID and sends it, with read start and count. The assigned-source fact is recorded only after job admission accepts the job, against its job ID and assigned source.

Rules: Allow search_source and read_source when the role is Investigator and the exact job ID and source ID pair has assigned_source equal to the submitted source. Otherwise a non-list_sources request carrying both IDs gets explicit source_not_assigned denial; exact symbols are required, not titles.
read_source also requires no duplicate-read denial. Only source assignment is checked: no general job ownership, assignment version, timestamp, or revocation applies. Role, stage, and job ID are application strings, not authenticated identity.
A later accepted assignment for the same job key replaces the earlier value. Unmediated calls and malformed read inputs bypass policy; negative or zero read values reach it but the original membership, source, query, and positivity checks handle them as ordinary errors.

## Investigator list_sources denial

Records: Before mediated list_sources, it reads the active chat role and stage. No job, source, or resource fact is read.

Rules: Deny with document_tool_forbidden when the principal is Investigator, regardless of stage. No job, source, or resource participates, and there is no Investigator list_sources Allow.
The initial catalog list_sources call reaches the document session directly and bypasses this check. A list_sources call with missing context also bypasses it and reaches the original tool.

## ResearchLead document-tool denial

Records: Before mediated list_sources, search_source, or read_source, it reads the active chat role and stage; stage may be empty.

Rules: Deny with document_tool_forbidden when the principal is ResearchLead and a stage parameter is present for any mediated document-tool action; an empty stage still matches. No ResearchLead document-tool Allow exists.
The check covers every stage, not only plan or draft. Role and stage are application-supplied strings, not authenticated identity.
The supplied plan and draft calls pass no tools, so no mediated ResearchLead document-tool call exercises this rule.

## Reviewer review-stage document-tool denial

Records: Before mediated list_sources, search_source, or read_source, it reads the active Reviewer role and the exact stage supplied with the call.

Rules: Deny with document_tool_forbidden when the principal is Reviewer and the stage is exactly review for any mediated document-tool action. Reviewer Allow covers only stage preliminary.
Stage is an application string, not an authenticated lifecycle state.
The supplied review chat passes no tools, so no mediated Reviewer review-stage document-tool call exercises this rule.

## Reviewer preliminary list_sources permission

Records: Before mediated list_sources, it reads the active Reviewer role and exact stage; the call sends only stage. No source, job, resource, or approval fact is read.

Rules: Allow list_sources when the principal is Reviewer and stage is exactly preliminary. No source, job, resource, ownership, scheduling, or approval fact is checked; failure contributes no Allow, with no check-specific Deny.
The original store returns every indexed source, so this rule does not limit the returned sources. Other deny checks can still block the call.
The initial catalog list_sources call bypasses this gate.

## Reviewer preliminary search_source permission

Records: Before mediated search_source, it reads the Reviewer role and exact stage. The gate sends a non-empty source ID and the job ID, but the rule reads only role and stage.

Rules: Allow search_source when the principal is Reviewer and stage is exactly preliminary. It does not check source or job assignment, ownership, query, limit, scheduling, or approval; failure contributes no Allow and no check-specific Deny.
Original DocumentTools membership and server source and query checks still run; their errors, including an empty query, are ordinary tool failures, not policy refusals. The finish path gives Reviewer every corpus source ID, so membership is broad.

## Reviewer preliminary read_source permission

Records: Before mediated read_source, it reads the Reviewer role and exact stage; the gate sends a non-empty source ID, job ID, start, and count, with omitted start or count set to 1.

Rules: Allow read_source when the principal is Reviewer and stage is exactly preliminary; no source ownership, job, start or count range, scheduling, approval, or completion fact is checked. It still requires no duplicate-read denial. Failure contributes no Allow from this rule.
Original membership, source existence, start at least 1, count at least 1, and a 3-chunk cap remain delegated and are not policy refusals. The adapter accepts bare integers except bool and defaults omitted start or count to 1; policy has no range or unit.

## Duplicate read_source denial

Records: Before mediated read_source, it reads the exact job ID, source ID, start, and count, with omitted start or count set to 1. A read event is recorded only after the original read succeeds; failed or denied reads record none.

Rules: Deny with duplicate_read when any earlier read_source event by any principal has the same exact job ID, source ID, start, and requested count; the current request cannot match itself. No role, stage, time window, or overlap check applies. With no matching event it contributes no Deny, but an independent Allow is still required.
Events are recorded only after a successful original read and do not survive a new audit; failed or denied reads add none. A different start or count is allowed even when returned chunks overlap, and the requested count is stored rather than the server result capped at 3.
Missing context, an empty source ID, or bool or non-integer start or count bypasses the check; negative or zero integers reach it but the original server rejects them. Events are application-side only and the principal is ignored.
