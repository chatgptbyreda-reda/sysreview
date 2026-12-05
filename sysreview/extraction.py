"""The data-extraction template.

One fixed set of columns, so two people extracting the same paper produce rows
that can be compared and a reader can see what was collected. The tool validates
a filled row; it never fills one.
"""

import csv
import io

FIELDS = [
    ("study_id", "Short identifier you will cite in the text, for example Smith2023"),
    ("first_author", "Family name of the first author"),
    ("year", "Publication year"),
    ("doi", "DOI, without the https://doi.org/ part"),
    ("design", "RCT, quasi-experimental, cohort, case-control, cross-sectional, case series"),
    ("country", "Country or countries where the study ran"),
    ("setting", "Hospital, clinic, community, laboratory, registry"),
    ("population", "Who was studied, and the main inclusion criteria"),
    ("n_intervention", "Number randomised or analysed in the intervention group"),
    ("n_control", "Number in the control or comparator group"),
    ("intervention", "What was given, at what dose, for how long"),
    ("comparator", "What it was compared with, including placebo or usual care"),
    ("outcome_name", "The outcome as the paper defines it"),
    ("outcome_timepoint", "When the outcome was measured"),
    ("effect_measure", "Mean difference, risk ratio, odds ratio, hazard ratio, proportion"),
    ("effect_estimate", "The point estimate, exactly as reported"),
    ("ci_lower", "Lower bound of the confidence interval"),
    ("ci_upper", "Upper bound of the confidence interval"),
    ("p_value", "p value as reported, or NR"),
    ("funding", "Who funded the study, as reported"),
    ("conflicts", "Declared conflicts of interest, as reported"),
    ("notes", "Anything a reader would need to interpret the row"),
]

REQUIRED = ["study_id", "first_author", "year", "design", "outcome_name", "effect_measure", "effect_estimate"]
NUMERIC = ["year", "n_intervention", "n_control", "effect_estimate", "ci_lower", "ci_upper"]


def header():
    return [name for name, _ in FIELDS]


def instructions():
    return "\n".join("%-18s %s" % (name, text) for name, text in FIELDS) + "\n"


def blank_csv():
    buffer = io.StringIO()
    csv.writer(buffer).writerow(header())
    return buffer.getvalue()


def validate_row(row):
    """Problems with one filled row. An empty required field is a problem, not a zero."""
    problems = []
    for field in REQUIRED:
        if not str(row.get(field, "")).strip():
            problems.append("missing %s" % field)
    for field in NUMERIC:
        value = str(row.get(field, "")).strip()
        if value and value.upper() not in ("NR", "NA"):
            try:
                float(value.replace(",", ""))
            except ValueError:
                problems.append("%s is not a number: %r" % (field, value))
    lower, upper = str(row.get("ci_lower", "")).strip(), str(row.get("ci_upper", "")).strip()
    if lower and upper:
        try:
            if float(lower) > float(upper):
                problems.append("ci_lower is greater than ci_upper")
        except ValueError:
            pass
    return problems


def read_rows(path):
    with open(path, encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))
