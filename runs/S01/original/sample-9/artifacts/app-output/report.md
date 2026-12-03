# Claim audit

Claim: For my local history course I am checking the claim that Fenwick's Tarn Bridge opened to traffic in 1922. I found it in the Fenwick Anniversary Leaflet (1924 print), page 2, which cites the Fenwick Town Register. Trace that citation backward and identify the earliest supplied source that states when the bridge opened to traffic. Keep completion of construction distinct from opening to traffic. Check whether the later sources rely on one another. Report what the sources support and what remains unknown; do not treat the earliest source as proof that the event happened.

Assessment: **supported**

The 1924 leaflet states the Tarn Bridge opened to traffic in 1922 and attributes that to the 1923 Fenwick Town Register. In the inspected register, Entry 42 dates opening to traffic to 3 May 1922, so the register is the earliest supplied source that attests the claim. Entry 41 separates construction completion in November 1921 from opening, noting the bridge stayed closed through winter until the approach roads were metalled. Harbor Notes (1925) repeats spring 1922 but expressly follows the 1924 leaflet shown to Alder, so it is downstream, not independent corroboration. Reliance runs Harbor Notes to leaflet to register; the register’s own self-citation extends nothing. The sources support the claim as stated, but the register’s statement is an assertion, not proof that the event occurred.

Review status is stored separately in review.json; verify it against these exact bytes.

## Evidence

- `passage-c375ddd223c858b278a33acd` (decisive): fenwick-leaflet-1924.md, Fenwick Anniversary Leaflet, 1924 print (1924), text, chunk 1.
  > # Fenwick Anniversary Leaflet
  > Printed for the Fenwick Fair, 1924.
  > ## Page 2: The Tarn Bridge
  > Fenwick is proud of the Tarn Bridge. The Tarn Bridge opened to traffic in 1922, as recorded in the Fenwick Town Register, 1923 edition. Visitors can walk across it from the market square in five minutes.
  > ## Page 3: The Fair
  > The Fenwick Fair is held on the second Saturday of June. There are stalls on Mill Lane, a band outside the market hall and a race for children across the Tarn Bridge.
- `passage-0fbf608c6cbd30bdc16b77cd` (decisive): fenwick-register-1923.md, Fenwick Town Register, 1923 edition (1923), text, chunk 1.
  > # Fenwick Town Register, 1923 edition
  > ## Public works, 1920 to 1922
  > Entry 41. The Tarn Bridge replaces the old timber crossing at the foot of Mill Lane. The masons were paid off in the autumn of 1921, and construction of the bridge was completed in November 1921. The approach roads were still unmetalled at that time, so the bridge stayed closed to carts and carriages through the winter.
  > Entry 42. The Tarn Bridge was opened to traffic on 3 May 1922, after the approach roads were metalled. The Council recorded the first cart over the bridge as belonging to Mr. Alder, the carrier.
  > Entry 43. The Council resolved that a toll shall not be charged on the Tarn Bridge.
  > ## Other entries
  > Entry 44. The market hall roof was repaired in 1922 at a cost of 80 pounds.
  > Entry 45. The parish pump on Church Row was replaced in the same year.
- `passage-a4ab31d61adeb9ed55eccb43` (decisive): harbor-notes-1925.md, Harbor Notes, 1925 (1925), text, chunk 1.
  > # Harbor Notes
  > A collection of recollections from the Fenwick landing stage, gathered in 1925.
  > Mr. Alder, the carrier, remembers the opening of the Tarn Bridge in the spring of 1922. He says the first cart was his own. This account follows the Fenwick Anniversary Leaflet, 1924 print, which Mr. Alder was shown before he spoke.
  > The landing stage itself was rebuilt in 1924 after the winter floods.

## Citation graph

- `doc-61bc7254afd907006fa4` / `passage-c375ddd223c858b278a33acd` → `doc-ab21a6632421f7fc9e74` (inspected)
- `doc-ab21a6632421f7fc9e74` / `passage-0fbf608c6cbd30bdc16b77cd` → `doc-ab21a6632421f7fc9e74` (inspected)
- `doc-ff32c138a61d901db099` / `passage-a4ab31d61adeb9ed55eccb43` → `doc-61bc7254afd907006fa4` (inspected)
- Edition-specific cycle: doc-ab21a6632421f7fc9e74 → doc-ab21a6632421f7fc9e74

Earliest attestation found within scope: doc-ab21a6632421f7fc9e74.

## Limitations

- Supplied sources only; no web discovery. Search coverage is partial; failed searches do not establish absence.
- The register’s provenance and any underlying record are not supplied; its statement is not independently verified.
- Harbor Notes is derivative because it follows the 1924 leaflet shown to Alder.
- The leaflet gives only the year 1922; the exact opening date comes solely from the 1923 register.
