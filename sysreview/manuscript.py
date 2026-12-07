"""A manuscript scaffold built from what the review already contains.

The scaffold is a skeleton with holes in it. It fills in only what the review
files already say: the question, the search strings and their dates, the
PRISMA counts, the studies that were pooled and the numbers the pooling
produced. Everything that needs a human sentence is left as a marker that
starts with TODO, so an unfinished manuscript cannot be mistaken for a
finished one.

It writes no findings, no interpretation and no conclusion. If a section needs
a judgement, the scaffold says what the judgement is about and stops.
"""

import json

TODO = "[TODO: %s]"


def _marker(text):
    return TODO % text


def _read_json(path):
    if not path:
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _fmt(value, digits=3):
    if isinstance(value, float):
        return ("%%.%dg" % digits) % value
    return str(value)


def _search_section(searches):
    if not searches:
        return [_marker("paste the search strings, or run sysreview search and pass --searches")]
    lines = ["The following databases were searched.", ""]
    queries = searches.get("queries", []) if isinstance(searches, dict) else searches
    for query in queries:
        lines.append("**%s**" % query.get("database", "database"))
        lines.append("")
        lines.append("```")
        lines.append(query.get("query", ""))
        lines.append("```")
        lines.append("")
        if query.get("searched_on"):
            lines.append("Searched on %s." % query["searched_on"])
            lines.append("")
    return lines


def _prisma_section(flow):
    if not flow:
        return [_marker("run sysreview prisma and pass --prisma with the counts")]
    keys = [
        ("records_identified", "Records identified"),
        ("duplicates_removed", "Duplicates removed"),
        ("records_screened", "Records screened"),
        ("records_excluded", "Records excluded at title and abstract"),
        ("full_text_assessed", "Full-text reports assessed"),
        ("full_text_excluded", "Full-text reports excluded"),
        ("studies_included", "Studies included in the review"),
    ]
    lines = ["| Stage | Count |", "| --- | --- |"]
    for key, label in keys:
        if key in flow:
            lines.append("| %s | %s |" % (label, flow[key]))
    lines.append("")
    lines.append(_marker("state the reasons for each exclusion, with counts"))
    return lines


def _pooling_section(pooled):
    if not pooled:
        return [_marker("run sysreview pool and pass --pooled, or say that no meta-analysis was done and why")]
    if pooled.get("error"):
        return ["No pooled estimate was calculated: %s." % pooled["error"]]
    measure = pooled.get("measure", "effect")
    random = pooled.get("random") or {}
    het = pooled.get("heterogeneity") or {}
    kh = pooled.get("knapp_hartung") or {}
    lines = [
        "The pooled %s was %s (95%% CI %s to %s) under a random-effects model, "
        "with I-squared of %s percent (Q = %s, df = %d, p = %s) and tau of %s."
        % (measure,
           _fmt(random.get("estimate")), _fmt(random.get("ci_low")), _fmt(random.get("ci_high")),
           _fmt(het.get("i_squared"), 2), _fmt(het.get("q")), het.get("df", 0),
           _fmt(het.get("q_p_value")), _fmt(het.get("tau"))),
    ]
    if kh:
        lines.append("")
        lines.append("With the Knapp-Hartung adjustment the interval was %s to %s."
                     % (_fmt(kh.get("ci_low")), _fmt(kh.get("ci_high"))))
    egger = pooled.get("egger") or {}
    if egger and not egger.get("error"):
        lines.append("")
        lines.append("Egger's test gave an intercept of %s (SE %s) and a slope of %s (t = %s on %d df, p = %s)."
                     % (_fmt(egger.get("intercept")), _fmt(egger.get("intercept_se")),
                        _fmt(egger.get("slope")), _fmt(egger.get("t")),
                        egger.get("df", 0), _fmt(egger.get("p_value"))))
        if egger.get("low_power"):
            lines.append("")
            lines.append("With %d studies this test has little power, so the result should not be read as "
                         "evidence that small-study effects are absent." % egger.get("k", 0))
    lines.append("")
    lines.append(_marker("interpret these numbers: what they mean for the question, and what they do not"))
    return lines


def _studies_table(pooled):
    studies = (pooled or {}).get("studies") or []
    if not studies:
        return []
    lines = ["| Study | Effect | Standard error |", "| --- | --- | --- |"]
    for study in studies:
        lines.append("| %s | %s | %s |" % (study.get("study", ""), _fmt(study.get("effect")),
                                           _fmt(study.get("se"))))
    return lines


def scaffold(searches=None, prisma=None, pooled=None, extraction_columns=None,
             rob_tools=None, label="", author=""):
    """Build the manuscript skeleton as Markdown.

    Every argument is optional; a missing piece becomes a TODO marker rather
    than a sentence the tool made up.
    """
    title = label or _marker("state the review question as a title")
    lines = []
    lines.append("# %s" % title)
    lines.append("")
    if author:
        lines.append("Author: %s" % author)
        lines.append("")
    lines.append(_marker("confirm the author list, affiliations and corresponding author"))
    lines.append("")

    lines.append("## Abstract")
    lines.append("")
    lines.append("**Background.** %s" % _marker("one or two sentences on why the question matters"))
    lines.append("")
    lines.append("**Methods.** %s" % _marker("databases searched, dates, number of studies, model used"))
    lines.append("")
    lines.append("**Results.** %s" % _marker("the pooled estimate with its interval, and the heterogeneity"))
    lines.append("")
    lines.append("**Conclusions.** %s" % _marker("what the review supports, in the author's words"))
    lines.append("")

    lines.append("## Introduction")
    lines.append("")
    lines.append(_marker("the clinical or scientific background"))
    lines.append("")
    lines.append(_marker("what is already known, and the gap this review addresses"))
    lines.append("")
    lines.append(_marker("the review question in PICO form"))
    lines.append("")

    lines.append("## Methods")
    lines.append("")
    lines.append("### Search strategy")
    lines.append("")
    lines.extend(_search_section(searches))
    lines.append("")
    lines.append("### Eligibility and screening")
    lines.append("")
    lines.append(_marker("state the inclusion and exclusion criteria, and who screened, and how disagreements were settled"))
    lines.append("")
    lines.append("### Data extraction")
    lines.append("")
    if extraction_columns:
        lines.append("Data were extracted into a fixed table of %d fields: %s."
                     % (len(extraction_columns), ", ".join(extraction_columns)))
    else:
        lines.append(_marker("state the fields extracted, or run sysreview extract --instructions"))
    lines.append("")
    lines.append(_marker("state who extracted, and whether extraction was duplicated"))
    lines.append("")
    lines.append("### Risk of bias")
    lines.append("")
    if rob_tools:
        lines.append("Risk of bias was assessed with %s." % ", ".join(rob_tools))
    else:
        lines.append(_marker("name the risk-of-bias tools and the domains"))
    lines.append("")
    lines.append(_marker("state who assessed, and how the overall judgement was reached"))
    lines.append("")
    lines.append("### Synthesis")
    lines.append("")
    lines.extend(_pooling_section(pooled))
    lines.append("")

    lines.append("## Results")
    lines.append("")
    lines.append("### Study selection")
    lines.append("")
    lines.extend(_prisma_section(prisma))
    lines.append("")
    lines.append("### Study characteristics")
    lines.append("")
    lines.append(_marker("summarise the included studies, or attach the extraction table as a table"))
    lines.append("")
    table = _studies_table(pooled)
    if table:
        lines.append("### Pooled studies")
        lines.append("")
        lines.extend(table)
        lines.append("")
    lines.append("### Risk of bias in the included studies")
    lines.append("")
    lines.append(_marker("summarise the risk-of-bias judgements across studies"))
    lines.append("")
    lines.append("### Synthesis")
    lines.append("")
    lines.append(_marker("present the forest and funnel plots, and describe what they show"))
    lines.append("")

    lines.append("## Discussion")
    lines.append("")
    lines.append(_marker("the main findings, in one paragraph"))
    lines.append("")
    lines.append(_marker("how this compares with earlier reviews"))
    lines.append("")
    lines.append(_marker("limitations of the evidence and of this review"))
    lines.append("")
    lines.append(_marker("what should be done next, for practice and for research"))
    lines.append("")

    lines.append("## Declarations")
    lines.append("")
    lines.append(_marker("funding, conflicts of interest, data availability, registration "
                            "number, and how any AI tools were used"))
    lines.append("")
    lines.append("## References")
    lines.append("")
    lines.append(_marker("the reference list, or the .bib file this review was built from"))
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("_Scaffold written by sysreview from the review files. The numbers above come from those files; "
                 "every sentence marked TODO is a sentence the author has to write. The tool did not write a "
                 "finding, an interpretation or a conclusion._")
    lines.append("")
    return "\n".join(lines)


def count_todos(text):
    """How many decisions are still open in a scaffold."""
    return text.count("[TODO:")


def todo_list(text):
    """The open markers, in the order they appear."""
    out = []
    start = 0
    while True:
        index = text.find("[TODO:", start)
        if index == -1:
            return out
        end = text.find("]", index)
        if end == -1:
            return out
        out.append(text[index + 7:end].strip())
        start = end + 1
