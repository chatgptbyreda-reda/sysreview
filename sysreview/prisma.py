"""PRISMA 2020 flow counts, with the arithmetic checked.

The tool does not decide what was excluded; it records what the author says
happened and refuses to print a flow diagram whose numbers do not add up.
"""

FLOW_FIELDS = [
    "identified_pubmed",
    "identified_scopus",
    "identified_wos",
    "identified_other",
    "duplicates_removed",
    "screened_title_abstract",
    "excluded_title_abstract",
    "reports_sought",
    "reports_not_retrieved",
    "assessed_full_text",
    "excluded_full_text",
    "included_in_review",
    "included_in_meta_analysis",
]


def blank_flow():
    return {field: 0 for field in FLOW_FIELDS}


def check(flow):
    """Return a list of problems; an empty list means the numbers reconcile."""
    problems = []
    identified = sum(
        flow.get(field, 0)
        for field in ("identified_pubmed", "identified_scopus", "identified_wos", "identified_other")
    )
    screened = flow.get("screened_title_abstract", 0)
    if identified - flow.get("duplicates_removed", 0) != screened:
        problems.append(
            "identified (%d) minus duplicates removed (%d) does not equal screened (%d)"
            % (identified, flow.get("duplicates_removed", 0), screened)
        )
    if screened - flow.get("excluded_title_abstract", 0) != flow.get("reports_sought", 0):
        problems.append(
            "screened (%d) minus excluded at title/abstract (%d) does not equal reports sought (%d)"
            % (screened, flow.get("excluded_title_abstract", 0), flow.get("reports_sought", 0))
        )
    assessed = flow.get("reports_sought", 0) - flow.get("reports_not_retrieved", 0)
    if assessed != flow.get("assessed_full_text", 0):
        problems.append(
            "reports sought minus not retrieved does not equal assessed full text (%d vs %d)"
            % (assessed, flow.get("assessed_full_text", 0))
        )
    if flow.get("assessed_full_text", 0) - flow.get("excluded_full_text", 0) != flow.get("included_in_review", 0):
        problems.append(
            "assessed full text minus excluded does not equal included in review"
        )
    if flow.get("included_in_meta_analysis", 0) > flow.get("included_in_review", 0):
        problems.append("studies in the meta-analysis exceed studies included in the review")
    return problems


def render(flow):
    identified = sum(
        flow.get(field, 0)
        for field in ("identified_pubmed", "identified_scopus", "identified_wos", "identified_other")
    )
    lines = [
        "PRISMA 2020 flow",
        "",
        "Records identified: %d" % identified,
        "  PubMed: %d" % flow.get("identified_pubmed", 0),
        "  Scopus: %d" % flow.get("identified_scopus", 0),
        "  Web of Science: %d" % flow.get("identified_wos", 0),
        "  Other sources: %d" % flow.get("identified_other", 0),
        "Duplicates removed: %d" % flow.get("duplicates_removed", 0),
        "Records screened (title/abstract): %d" % flow.get("screened_title_abstract", 0),
        "Excluded at title/abstract: %d" % flow.get("excluded_title_abstract", 0),
        "Reports sought for retrieval: %d" % flow.get("reports_sought", 0),
        "Reports not retrieved: %d" % flow.get("reports_not_retrieved", 0),
        "Reports assessed for eligibility: %d" % flow.get("assessed_full_text", 0),
        "Excluded at full text: %d" % flow.get("excluded_full_text", 0),
        "Studies included in review: %d" % flow.get("included_in_review", 0),
        "Studies included in meta-analysis: %d" % flow.get("included_in_meta_analysis", 0),
    ]
    problems = check(flow)
    if problems:
        lines.extend(["", "These numbers do not reconcile:"])
        lines.extend("  - %s" % problem for problem in problems)
    return "\n".join(lines) + "\n"
