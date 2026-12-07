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

## Disclosure

Most journals now ask how AI tools were used, and the answer has to be true.
This tool does bookkeeping: it builds search strings, deduplicates, counts,
prints arithmetic and writes a scaffold with the holes marked. It does not
write the review, choose what to include or interpret a result. If you use it,
say so in the AI-use statement, name the tool and say what it did. The scaffold
leaves that statement as a TODO instead of filling it in.

## Status

What works today:

| Part | State |
| --- | --- |
| Reproducible search strings for PubMed, Scopus and Web of Science | working |
| RIS and CSV import from database exports | working |
| Deduplication across databases (DOI, then PMID, then title and year) | working |
| PRISMA 2020 flow counts, with the arithmetic checked | working |
| Fixed data-extraction template, with a validator | working |
| Risk-of-bias worksheets (RoB 2, ROBINS-I), with a completeness check | working |
| Random-effects pooling (DerSimonian-Laird) with I-squared, tau and a prediction interval | working |
| Knapp-Hartung adjusted interval beside the model-based one | working |
| Forest plots and funnel plots as SVG, no dependencies | working |
| Egger's test for small-study effects, with the low-power warning below ten studies | working |
| Append-only audit log (UTC timestamp, actor, action, subject) | working |
| Manuscript scaffold: your numbers, with every open decision marked | working |

Phases one, two and the manuscript scaffold work now. The journal-requirements
database lives in a separate repository,
[journal-reqs](https://github.com/chatgptbyreda-reda/journal-reqs).

## Quick start from the command line

```bash
# 1. the search strings, and the appendix text to paste into the manuscript
python3 -m sysreview search --pico pico.json --from-year 2015 --to-year 2026 \
    --out searches.json --audit review/audit.jsonl --actor "RR"

# 2. import what each database exported (RIS or CSV), keeping the source labels
python3 -m sysreview import --source pubmed:pubmed.ris --source scopus:scopus.csv \
    --source wos:wos.ris --out records.json --audit review/audit.jsonl --actor "RR"

# 3. deduplicate; the duplicates file says which key matched each drop
python3 -m sysreview dedupe --records records.json --out unique.json \
    --audit review/audit.jsonl --actor "RR"

# 4. the PRISMA flow; it refuses to print numbers that do not reconcile
python3 -m sysreview prisma --flow flow.json --audit review/audit.jsonl --actor "RR"

# 5. the extraction table and the risk-of-bias worksheets
python3 -m sysreview extract --out extraction.csv --instructions
python3 -m sysreview rob --tool rob2 --study Smith2023 --assessor "RR" --out rob2-smith2023.json
python3 -m sysreview rob --check rob2-smith2023.json
python3 -m sysreview check-extraction --rows extraction.csv

# 6. pool the effects and draw the forest plot
python3 -m sysreview pool --effects effects.csv --measure OR --label "Treatment vs control" \
    --out pooled.json --forest forest.svg --funnel funnel.svg \
    --audit review/audit.jsonl --actor "RR"
```

# 7. the manuscript scaffold: the numbers you already produced, and nothing else
python3 -m sysreview manuscript --searches searches.json --prisma flow.json \
    --pooled pooled.json --extraction --rob --label "Working title" \
    --out manuscript.md --audit review/audit.jsonl --actor "RR"

`effects.csv` is one row per study, with the effect and either a standard error
or the confidence interval it came with:

```csv
study,effect,ci_low,ci_high
Smith2023,0.8,0.5,1.2
Jones2021,0.6,0.4,0.9
Ali2022,1.1,0.8,1.5
```

`pico.json` is a small file of lists:

```json
{
  "population": ["vitiligo", "leukoderma"],
  "intervention": ["ruxolitinib", "Janus kinase inhibitor"],
  "comparison": ["placebo"],
  "outcome": ["repigmentation"]
}
```

## Quick start from Python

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
- **Manuscript**: fills in only what the review files already contain. Every
  sentence that needs a person is a `[TODO: ...]` marker, and the command prints
  how many are open. It writes no finding, no interpretation and no conclusion.

## Install and test

```bash
git clone https://github.com/chatgptbyreda-reda/sysreview.git
cd sysreview
python3 -m unittest discover -s tests -v
```

Python 3.8 or newer, standard library only, no accounts and no API keys.

## Licence

MIT. See [LICENSE](LICENSE).
