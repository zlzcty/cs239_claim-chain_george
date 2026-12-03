# Claim audit

Claim: Claim from a village brochure: Wexcombe Priory was founded in 1189. For my medieval history course, trace this claim back through the supplied documents one step at a time. Check the brochure first, then the source it cites, then the source that one cites, and let each later check build on the finding of the check before it. Identify the earliest supplied source that states the foundation year, and say what that source supports. Separate what a source says from what it borrows from an earlier one, and report what remains unknown.

Assessment: **supported**

The 1962 brochure asserts 1189 and cites Hallam's 1934 Survey, but supplies no independent evidence. Hallam repeats that the date is "generally said" and expressly derives it from the 1302 cartulary, folio 2, noting he never saw the lost original and relied on the copyist. The 1302 cartulary explicitly dates the foundation charter to 1189 and cites no earlier supplied source. The chain therefore terminates at the cartulary, the earliest supplied attestation, not at an original or independent witness. The cartulary supports that the copy states 1189; it cannot establish what the lost original said or verify the event. No supplied source gives a conflicting year.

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
- The 1302 cartulary is a copy; the original foundation charter is lost, so whether the copyist accurately reproduced its wording and year remains unknown.
- No independent corroboration of 1189 appears in the supplied corpus; the later statements are derivative.
- The cartulary's "year of the long frost" dating clause is uncorroborated by any supplied source.
