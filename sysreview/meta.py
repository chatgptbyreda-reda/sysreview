"""Random-effects pooling for a small set of study effects.

The tool does the arithmetic. It does not choose your model, your effect
measure or your studies: you supply the per-study effects and their
uncertainty, and it reports what the numbers give, including the cases where
the numbers do not support a pooled estimate at all.

Input is a CSV with a header row and these columns:

    study      a label, for example Smith2023
    effect     the effect as reported for this measure
    ci_low     lower bound of the 95% confidence interval
    ci_high    upper bound of the 95% confidence interval
    se         optional; if given it is used instead of ci_low and ci_high
    n          optional; only carried into the output

For ratio measures (OR, RR, HR) the pooling happens on the log scale and the
results are exponentiated back. For MD and SMD it happens on the reported
scale. The random-effects method is DerSimonian-Laird, which is what most
reviews still use; the fixed-effect estimate is reported beside it so the
difference is visible rather than hidden.

The arithmetic lives in stats.py and the forest plot in forest.py; this module
reads the file, checks the rows and writes the summary.
"""

import csv
import math

from .forest import forest_svg
from .funnel import funnel_svg
from .stats import (
    LINEAR_MEASURES,
    RATIO_MEASURES,
    Z_95,
    back_transform,
    chi2_sf as _chi2_sf,
    egger,
    knapp_hartung,
    pool_studies,
    t95 as _t95,
    t_two_sided_p,
)

__all__ = [
    "LINEAR_MEASURES",
    "RATIO_MEASURES",
    "Z_95",
    "funnel_svg",
    "forest_svg",
    "pool",
    "prepare",
    "read_effects",
    "summary_text",
]


def _number(value, name, study):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("%s: %s is not a number (%r)" % (study, name, value))


def read_effects(path):
    """Read the effects CSV into a list of dictionaries, with no pooling yet."""
    with open(path, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("the effects file has no header row")
        fields = {name.strip().lower() for name in reader.fieldnames if name}
        missing = {"study", "effect"} - fields
        if missing:
            raise ValueError("the effects file needs columns: %s" % ", ".join(sorted(missing)))
        if "se" not in fields and not {"ci_low", "ci_high"} <= fields:
            raise ValueError("the effects file needs either an se column or ci_low and ci_high")
        rows = []
        for raw in reader:
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            if not any(row.values()):
                continue
            rows.append(row)
    return rows


def prepare(rows, measure):
    """Turn raw rows into studies on the scale that gets pooled.

    Returns (studies, problems). A study that cannot be used is left out and
    named in problems; nothing is invented to fill a gap.
    """
    measure = measure.upper()
    if measure not in RATIO_MEASURES and measure not in LINEAR_MEASURES:
        raise ValueError("unknown measure %r; use one of %s"
                         % (measure, ", ".join(RATIO_MEASURES + LINEAR_MEASURES)))
    log_scale = measure in RATIO_MEASURES
    studies = []
    problems = []
    for row in rows:
        label = row.get("study") or "(unnamed study)"
        try:
            effect = _number(row.get("effect"), "effect", label)
        except ValueError as error:
            problems.append(str(error))
            continue
        se = None
        if row.get("se"):
            try:
                se = _number(row.get("se"), "se", label)
            except ValueError as error:
                problems.append(str(error))
                continue
        elif row.get("ci_low") and row.get("ci_high"):
            low = _number(row.get("ci_low"), "ci_low", label)
            high = _number(row.get("ci_high"), "ci_high", label)
            if high <= low:
                problems.append("%s: ci_high (%g) is not above ci_low (%g)" % (label, high, low))
                continue
            se = (high - low) / (2 * Z_95)
        if se is None:
            problems.append("%s: no se and no usable confidence interval" % label)
            continue
        if se <= 0:
            problems.append("%s: standard error must be above zero" % label)
            continue
        if log_scale:
            if effect <= 0:
                problems.append("%s: a ratio measure must be above zero (got %g)" % (label, effect))
                continue
            var = se * se
            # a reported interval on the ratio scale is the better source
            if row.get("ci_low") and row.get("ci_high"):
                low_value = _number(row.get("ci_low"), "ci_low", label)
                high_value = _number(row.get("ci_high"), "ci_high", label)
                if low_value > 0 and high_value > low_value:
                    var = ((math.log(high_value) - math.log(low_value)) / (2 * Z_95)) ** 2
            studies.append({
                "study": label,
                "effect": effect,
                "se": math.sqrt(var),
                "y": math.log(effect),
                "var": var,
                "n": row.get("n", ""),
            })
        else:
            studies.append({
                "study": label,
                "effect": effect,
                "se": se,
                "y": effect,
                "var": se * se,
                "n": row.get("n", ""),
            })
    return studies, problems


def pool(rows, measure="MD", label=""):
    """Pool the effects. Returns a result dictionary and never a guess.

    With fewer than two usable studies there is nothing to pool, and the
    result says so instead of printing a number.
    """
    measure = measure.upper()
    studies, problems = prepare(rows, measure)
    result = {
        "measure": measure,
        "label": label,
        "scale": "log" if measure in RATIO_MEASURES else "reported",
        "model": "random effects, DerSimonian-Laird; fixed effect reported beside it",
        "studies": studies,
        "excluded": problems,
    }
    pooled = pool_studies(studies, measure)
    for key, value in pooled.items():
        if key != "k":
            result[key] = value
    result["k"] = pooled["k"]
    if not result.get("error"):
        tau2 = result["heterogeneity"]["tau_squared"]
        result["knapp_hartung"] = knapp_hartung(studies, measure, tau2)
        result["egger"] = egger(studies)
    return result


def summary_text(result):
    """A plain-text summary of a pool() result, for the console and the paper."""
    lines = []
    measure = result["measure"]
    lines.append("Effect measure: %s (%s scale)" % (measure, result["scale"]))
    if result.get("error"):
        lines.append("Not pooled: %s." % result["error"])
        for problem in result.get("excluded", []):
            lines.append("  excluded: %s" % problem)
        return "\n".join(lines)
    het = result["heterogeneity"]
    lines.append("Studies: %d" % result["k"])
    lines.append("")
    lines.append("%-24s %9s %11s %11s %8s" % ("Study", "Effect", "95% CI low", "95% CI high", "Weight"))
    for study, weight in zip(result["studies"], result["weights"]):
        lines.append("%-24s %9.4g %11.4g %11.4g %7.1f%%" % (
            study["study"][:24], study["effect"],
            back_transform(study["y"] - Z_95 * study["se"], measure),
            back_transform(study["y"] + Z_95 * study["se"], measure),
            weight["weight_percent"]))
    lines.append("")
    for key, name in (("random", "Random effects"), ("fixed", "Fixed effect")):
        block = result[key]
        lines.append("%-16s %8.4g   95%% CI %.4g to %.4g" % (
            name, block["estimate"], block["ci_low"], block["ci_high"]))
    if result.get("knapp_hartung"):
        kh = result["knapp_hartung"]
        lines.append("%-16s %8.4g   95%% CI %.4g to %.4g   (t, df %d)" % (
            "Knapp-Hartung", kh["estimate"], kh["ci_low"], kh["ci_high"], kh["df"]))
    if result.get("prediction"):
        pred = result["prediction"]
        lines.append("%-16s %8.4g   95%% PI %.4g to %.4g" % (
            "Prediction", pred["estimate"], pred["ci_low"], pred["ci_high"]))
    lines.append("")
    lines.append("Heterogeneity: Q = %.3f (df %d, p = %.4f), I-squared = %.1f%%, tau = %.4g"
                 % (het["q"], het["df"], het["q_p_value"], het["i_squared"], het["tau"]))
    eg = result.get("egger") or {}
    if eg.get("error"):
        lines.append("Small-study effects: %s" % eg["error"])
    elif eg:
        lines.append("Egger's test: intercept %.3g (SE %.3g), slope %.3g (SE %.3g), t = %.3g on %d df, p = %.3f"
                     % (eg["intercept"], eg["intercept_se"], eg["slope"], eg["slope_se"],
                        eg["t"], eg["df"], eg["p_value"]))
        if eg.get("low_power"):
            lines.append("  ! only %d studies: below ten this test has little power, so a p value above 0.05 "
                         "does not show that there is no small-study effect" % eg["k"])
    for flag in result.get("flags", []):
        lines.append("  ! %s" % flag)
    for problem in result.get("excluded", []):
        lines.append("  excluded: %s" % problem)
    lines.append("")
    lines.append("The model, the measure and the studies are the author's choices; this is only the arithmetic.")
    return "\n".join(lines)
