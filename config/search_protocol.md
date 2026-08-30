# Search Protocol

## Review object

BPR, volume-delay functions (VDFs), and link performance functions for road
traffic assignment, planning, impedance, delay, and link travel time functional
relationships.

## Evidence universe

The first project version uses existing exports copied from the previous
workspace. The evidence universe is rebuilt by filtering four databases:

- Scopus
- Web of Science
- TRID
- IEEE Xplore

OpenAlex, PubMed, and arXiv exports from the older project are not part of the
main PRISMA universe for this narrowed review unless a later protocol revision
explicitly adds them.

## Filtering terms

Records are retained as candidate records when title, abstract, keywords, venue,
or searchable metadata contain at least one of:

- `volume delay function`
- `volume-delay function`
- `BPR function`
- standalone `BPR`
- `Bureau of Public Roads`
- `link performance function`

The string `BRP` is treated only as a possible typo flag and requires manual
review before it can support inclusion.

## Search-freeze date

The copied exports were produced on 2026-04-26 in the previous project. This
date should be treated as the provisional search-freeze date until manually
verified against source export records.

## Search principle

The search is not re-run at this setup stage. The initial task is to reconstruct
a narrower, reproducible candidate universe from existing database exports and
then screen records against BPR/VDF-specific eligibility criteria.
