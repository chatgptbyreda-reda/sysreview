"""The arithmetic behind the pooling, kept apart from reading files.

Nothing here decides anything. It takes studies that are already on the scale
that gets pooled, and returns the estimates, the intervals and the
heterogeneity statistics that follow from them.
"""

import math

Z_95 = 1.959963984540054

RATIO_MEASURES = ("OR", "RR", "HR", "IRR", "POR")
LINEAR_MEASURES = ("MD", "SMD", "RD", "BETA", "Z")

# Two-sided 95% t quantiles, df 1 to 30. Used for the prediction interval,
# which is wider than the confidence interval when heterogeneity is present.
_T95 = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
    8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
    15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
    21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056,
    27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
}


def t95(df):
    """Two-sided 95% t quantile, from a small table and then approximations."""
    if df in _T95:
        return _T95[df]
    if df <= 0:
        return None
    if df <= 60:
        return 2.000
    if df <= 120:
        return 1.980
    return 1.960


def chi2_sf(x, df):
    """Upper tail of the chi-square distribution (regularised gamma Q)."""
    if df <= 0 or x <= 0:
        return 1.0
    a = df / 2.0
    z = x / 2.0
    if z < a + 1.0:
        term = 1.0 / a
        total = term
        n = a
        for _ in range(500):
            n += 1.0
            term *= z / n
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(-z + a * math.log(z) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))
    tiny = 1e-300
    b = z + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(-z + a * math.log(z) - math.lgamma(a)) * h))


def back_transform(value, measure):
    """Return a pooled value to the scale the author reported it on."""
    return math.exp(value) if measure.upper() in RATIO_MEASURES else value


def pool_studies(studies, measure):
    """Pool studies that are already on the pooling scale.

    Each study needs "y" (the effect on the pooling scale), "var" (its
    variance) and "study" (a label). Fewer than two studies returns an error
    instead of a number.
    """
    measure = measure.upper()
    k = len(studies)
    result = {"k": k}
    if k < 2:
        result["error"] = ("only %d usable study" % k) if k else "no usable studies"
        result["note"] = "a pooled estimate needs at least two studies; nothing was pooled"
        return result

    w = [1.0 / s["var"] for s in studies]
    sum_w = sum(w)
    y_fixed = sum(wi * s["y"] for wi, s in zip(w, studies)) / sum_w
    se_fixed = math.sqrt(1.0 / sum_w)

    q = sum(wi * (s["y"] - y_fixed) ** 2 for wi, s in zip(w, studies))
    df = k - 1
    c = sum_w - sum(wi * wi for wi in w) / sum_w
    tau2 = max(0.0, (q - df) / c) if c > 0 else 0.0
    i2 = max(0.0, (q - df) / q) * 100.0 if q > 0 else 0.0
    q_p = chi2_sf(q, df)

    ws = [1.0 / (s["var"] + tau2) for s in studies]
    sum_ws = sum(ws)
    y_re = sum(wi * s["y"] for wi, s in zip(ws, studies)) / sum_ws
    se_re = math.sqrt(1.0 / sum_ws)

    result.update({
        "fixed": {
            "estimate": back_transform(y_fixed, measure),
            "ci_low": back_transform(y_fixed - Z_95 * se_fixed, measure),
            "ci_high": back_transform(y_fixed + Z_95 * se_fixed, measure),
            "se": se_fixed,
        },
        "random": {
            "estimate": back_transform(y_re, measure),
            "ci_low": back_transform(y_re - Z_95 * se_re, measure),
            "ci_high": back_transform(y_re + Z_95 * se_re, measure),
            "se": se_re,
        },
        "heterogeneity": {
            "q": q,
            "df": df,
            "q_p_value": q_p,
            "i_squared": i2,
            "tau_squared": tau2,
            "tau": math.sqrt(tau2),
        },
        "weights": [
            {"study": s["study"], "weight_percent": 100.0 * wi / sum_ws}
            for wi, s in zip(ws, studies)
        ],
    })

    if k >= 3:
        t = t95(k - 2)
        spread = math.sqrt(tau2 + se_re ** 2)
        result["prediction"] = {
            "estimate": back_transform(y_re, measure),
            "ci_low": back_transform(y_re - t * spread, measure),
            "ci_high": back_transform(y_re + t * spread, measure),
            "note": "where a future study's true effect would plausibly fall",
        }
    else:
        result["prediction"] = None

    flags = []
    if k < 5:
        flags.append("only %d studies: the heterogeneity statistics are unstable at this size" % k)
    if i2 >= 75:
        flags.append("I-squared of %.0f%% is substantial; the pooled number hides real disagreement between studies" % i2)
    if q_p < 0.10 and k >= 3:
        flags.append("the studies disagree more than chance would explain (Q p = %.3f)" % q_p)
    result["flags"] = flags
    return result
