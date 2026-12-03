# Claim audit

Claim: Claim from a village brochure: Wexcombe Priory was founded in 1189. For my medieval history course, trace this claim back through the supplied documents one step at a time. Check the brochure first, then the source it cites, then the source that one cites, and let each later check build on the finding of the check before it. Identify the earliest supplied source that states the foundation year, and say what that source supports. Separate what a source says from what it borrows from an earlier one, and report what remains unknown.

Assessment: **supported**

The brochure repeats 1189 and cites Hallam; Hallam repeats 1189 and cites the cartulary; the 1302 cartulary's folio 2 charter is the earliest supplied attestation and states 1189. The cartulary does not cite an earlier source, so within this corpus it supports the foundation year. The brochure and survey add no independent evidence: each borrows from the next source. Hallam notes he had not seen the lost original and relied on the copyist, so the cartulary's fidelity to the original and the meaning of the undated 'long frost' remain unresolved. Thus the claim is supported as reported by the earliest supplied source, not independently verified.

Review status is stored separately in review.json; verify it against these exact bytes.

## Evidence

- `passage-22743118c0bcdd7ac668cc28` (decisive): wexcombe-brochure-1962.md, Wexcombe Visitor Brochure, 1962 print (1962), text, chunk 1.
  > # Wexcombe Visitor Brochure
  > Wexcombe Parish Council, 1962 print.
  > ## The Priory
  > Wexcombe Priory is the oldest building in the valley. The Priory was founded in 1189, according to Hallam's Survey of the Priory Lands, 1934 edition. The ruined chapter house is open to visitors from Easter to September.
  > ## Getting here
  > Buses run from the station every hour. There is parking behind the village hall.
- `passage-ca42dad29dc3336cc8b4042e` (decisive): hallam-survey-1934.md, Hallam's Survey of the Priory Lands, 1934 edition (1934), text, chunk 1.
  > # Hallam's Survey of the Priory Lands, 1934 edition
  > ## Chapter 2: The foundation
  > The Priory is generally said to have been founded in 1189. I give that date on the authority of the Wexcombe Priory Cartulary, 1302 copy, folio 2, which carries the charter of foundation. I have not seen the original charter, which is lost, and I rely on the copyist for the wording and for the year.
  > ## Chapter 5: The lands
  > The Priory held about nine hundred acres in the valley by 1250, mostly pasture. Rents were paid at Michaelmas and Lady Day.
- `passage-69a897e02c1cb2d30228f824` (decisive): wexcombe-cartulary-1302.md, Wexcombe Priory Cartulary, 1302 copy (1302), text, chunk 1.
  > # Wexcombe Priory Cartulary, 1302 copy
  > ## Folio 2: Charter of foundation
  > Given at Wexcombe in the year of the Lord 1189, in the year of the long frost. Abbot Gerard, with the consent of the lord of the valley, founds a house of canons at Wexcombe and grants it the pasture below the ridge.
  > ## Folio 3: Grant of pasture
  > The lord confirms the grant of pasture to the canons and their successors, free of all service.

## Citation graph

- `doc-e051129dfc4cc7431662` / `passage-22743118c0bcdd7ac668cc28` → `doc-71f3b1e648ec566979e7` (inspected)
- `doc-71f3b1e648ec566979e7` / `passage-ca42dad29dc3336cc8b4042e` → `doc-a408a9bf2a1fba4d67f9` (inspected)

Earliest attestation found within scope: doc-a408a9bf2a1fba4d67f9.

## Limitations

- Supplied sources only; no web discovery. Search coverage is partial; failed searches do not establish absence.
- The 1302 cartulary is a copy; its fidelity to the lost original charter is unverified.
- The brochure and 1934 survey repeat the cartulary's date and are not independent corroboration.
- The 'year of the long frost' is undated and cannot independently confirm 1189.
