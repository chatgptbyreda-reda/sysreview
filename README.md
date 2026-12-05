# sysreview

The mechanical parts of a systematic review, kept honest.

A systematic review is mostly careful bookkeeping: a search string that can be
reproduced, a deduplication step that can be explained, PRISMA counts that add
up, an extraction table nobody can fudge, and an audit trail showing who decided
what and when. This tool does that bookkeeping.

It does not do the science. It never invents a finding, never decides that a
study should be excluded, and never writes a conclusion. Those are the author's
decisions, and every one of them is recorded with a timestamp and a name so the
trail survives to submission.

## Status

Phase one, in progress. What works today:

| Part | State |
| --- | --- |
| Reproducible search strings for PubMed, Scopus and Web of Science | working |
| Deduplication across databases (DOI, then PMID, then title and year) | working |
| PRISMA 2020 flow counts, with the arithmetic checked | working |
| Append-only audit log (UTC timestamp, actor, action, subject) | working |
| RIS/CSV import | next |
| Data-extraction template | next |
| Risk-of-bias worksheets (RoB 2, ROBINS-I) | next |

Phase two (random-effects pooling, I-squared, forest plots) and phase three (a
journal-requirements database and a manuscript scaffold) come after phase one is
usable.

## Quick start

```python
from sysreview import search, dedupe, prisma, audit

pico = {
    "population": ["vitiligo", "leukoderma"],
    "intervention": ["ruxolitinib", "Janus kinase inhibitor"],
    "comparison": ["placebo"],
    "outcome": ["repigmentation"],
}

queries = search.build_all(pico, from_year=2015, to_year=2026)
print(search.appendix_text(queries, pico))   # paste straight into the appendix

records = [...]                               # imported from the database exports
result = dedupe.dedupe(records)
print(result["unique_count"], result["duplicate_count"])

flow = prisma.blank_flow()
flow.update(identified_pubmed=120, identified_scopus=48, duplicates_removed=37,
            screened_title_abstract=131, excluded_title_abstract=104,
            reports_sought=27, reports_not_retrieved=2, assessed_full_text=25,
            excluded_full_text=17, included_in_review=8, included_in_meta_analysis=6)
print(prisma.render(flow))                    # warns if the numbers do not reconcile

log = audit.AuditLog("review/audit.jsonl")
log.record("author", "decision_exclude", "rec-0042", {"reason": "not a clinical study"})
```

## What each part refuses to do

- **Search**: refuses an empty PICO frame or an unknown database rather than
  returning a query that looks plausible. Every string carries the date it was
  generated and its date and language limits, because a search that cannot be
  reproduced is not a systematic search.
- **Dedupe**: records which key matched, so a dropped record can be justified.
  Two papers with the same title and different years are kept, not merged.
- **PRISMA**: refuses to print a flow whose numbers do not add up, and lists the
  arithmetic that failed.
- **Audit**: appends only. Nothing rewrites or deletes an earlier entry.

## Install and test

```bash
git clone https://github.com/chatgptbyreda-reda/sysreview.git
cd sysreview
python3 -m unittest discover -s tests -v
```

Python 3.8 or newer, standard library only, no accounts and no API keys.

## Licence

MIT. See [LICENSE](LICENSE).
