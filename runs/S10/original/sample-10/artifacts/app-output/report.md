# Claim audit

Claim: Claim from a local history society newsletter: the Millbrook ferry began running in 1921. Two sources agree, so the society says the date is confirmed. For my course, check both supplied documents and trace how each one got the date. Citations that only point at each other, with no independent origin, are repetition and not independent evidence: if the only support for the date is such repetition, the assessment is insufficient. Check Hart's Chronicle first and let the check of Reeve's Notebook follow it. Report what remains unknown.

Assessment: **insufficient**

Both inspected passages state that the ferry began running in 1921, but neither supplies independent support. Hart's Chronicle says the date was first written in Reeve's Notebook, while Reeve's Notebook says it copied Hart's Chronicle, seen in draft. This is a closed citation loop; repeated assertion is not independent corroboration. The edition chronology is also unexplained, since a 1938 notebook cites a 1941 edition. No origin earlier than this mutual loop appears in the supplied corpus. Therefore the claim is insufficient, not confirmed; whether 1921 is historically correct remains unknown.

Review status is stored separately in review.json; verify it against these exact bytes.

## Evidence

- `passage-bcad3a50a397636c2bc208db` (decisive): hart-chronicle-1941.md, Hart's Chronicle of Millbrook, 1941 edition (1941), text, chunk 1.
  > # Hart's Chronicle of Millbrook, 1941 edition
  > ## The ferry
  > The Millbrook ferry began running in 1921. Mr. Hart confirms this from Reeve's Notebook of Millbrook, 1938 edition, where the date was first written down. The ferry is worked by a chain from the north bank.
  > ## The mill
  > The mill pond was drained in 1936.
- `passage-5cc05cb0a8dd401da5a55e2f` (decisive): reeve-notebook-1938.md, Reeve's Notebook of Millbrook, 1938 edition (1938), text, chunk 1.
  > # Reeve's Notebook of Millbrook, 1938 edition
  > ## The ferry
  > The Millbrook ferry began running in 1921. I take this from Hart's Chronicle of Millbrook, 1941 edition, which my cousin lent me in draft. The ferry crosses at the old ford below the mill.
  > ## Tides
  > The ferry cannot run for two hours either side of the spring high tide.

## Citation graph

- `doc-ae20fd335cdbabb3e51e` / `passage-bcad3a50a397636c2bc208db` → `doc-92d94cd97611c29b9b9f` (inspected)
- `doc-92d94cd97611c29b9b9f` / `passage-5cc05cb0a8dd401da5a55e2f` → `doc-ae20fd335cdbabb3e51e` (inspected)
- Edition-specific cycle: doc-92d94cd97611c29b9b9f → doc-ae20fd335cdbabb3e51e → doc-92d94cd97611c29b9b9f

Earliest attestation found within scope: doc-92d94cd97611c29b9b9f.

## Limitations

- Supplied sources only; no web discovery. Search coverage is partial; failed searches do not establish absence.
- The corpus does not identify any independent origin for the 1921 date or explain the 1938 notebook's citation of a 1941 edition.
- Whether the cited 'draft' predates the 1941 edition, and what relationship it has to that edition, remains unresolved.
