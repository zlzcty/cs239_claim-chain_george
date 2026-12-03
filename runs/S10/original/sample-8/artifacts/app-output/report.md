# Claim audit

Claim: Claim from a local history society newsletter: the Millbrook ferry began running in 1921. Two sources agree, so the society says the date is confirmed. For my course, check both supplied documents and trace how each one got the date. Citations that only point at each other, with no independent origin, are repetition and not independent evidence: if the only support for the date is such repetition, the assessment is insufficient. Check Hart's Chronicle first and let the check of Reeve's Notebook follow it. Report what remains unknown.

Assessment: **insufficient**

Hart's Chronicle was checked first: it asserts the 1921 date but defers to Reeve's Notebook as where the date was first written down. Reeve's Notebook then asserts the same date but says it was taken from Hart's 1941 edition, reportedly lent in draft. The two passages therefore form a closed citation loop; their agreement is repeated assertion, not independent evidence. The catalog years (1938 and 1941) also leave the borrowing direction and draft chronology unresolved. The inspected passages contain no independent origin, contemporaneous record, or pre-1921 evidence. The claim that the ferry began in 1921 is therefore unconfirmed, and the actual start date remains unknown.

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
- The origin of the 1921 date and the direction of borrowing remain unresolved.
- Whether Hart's 1941 edition circulated in draft before Reeve's 1938 notebook is unknown.
