# Policy

These rules describe the intended behavior. Enforcement varies: the current application exposes only local document tools (list, search and read) and does not retrieve external sources. Prompt instructions guide model behavior but do not guarantee compliance.

P1. An Investigator MUST NOT call search_source or read_source on a source other than its assigned source, so its evidence comes only from that source.

P2. An Investigator MUST NOT call list_sources, because its task already includes the catalog.

P3. The Research Lead, and the Reviewer during final review, MUST NOT call document tools.

P4. A report MUST NOT be approved by any agent other than the Reviewer.

P5. The evidence sent to the Reviewer before the first draft MUST NOT contain Investigator assessments, reasoning or quotations.

P6. The question sent to an Investigator MUST NOT contain text read from a source (so document text cannot steer task assignment).

P7. An Investigator job that has document tools MUST call read_source on its assigned source, and analyze it, before returning its finding.

P8. The earliest source named in a draft MUST have a finding with a verified quotation.

P9. A draft MUST NOT call the claim "supported" or "contradicted" unless at least one finding says the same or "mixed". In other words, the draft cannot reach a stronger verdict than at least one Investigator.

P10. Within one job, an agent MUST NOT call read_source twice with the same source_id, start and count.

P11. An Investigator job MUST NOT start before every prerequisite finding is accepted.

P12. A report MUST NOT be approved while its review lists issues or required changes.