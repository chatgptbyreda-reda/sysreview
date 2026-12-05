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


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h


def beta_inc(a, b, x):
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t, df):
    """Two-sided p value for a t statistic with df degrees of freedom."""
    if df <= 0:
        return 1.0
    t = abs(float(t))
    if t == 0:
        return 1.0
    return beta_inc(df / 2.0, 0.5, df / (df + t * t))


def knapp_hartung(studies, measure, tau2):
    """Knapp-Hartung adjusted random-effects interval.

    Same point estimate as DerSimonian-Laird, but the variance comes from the
    spread of the study effects rather than from the model weights, and the
    interval uses a t quantile with k - 1 degrees of freedom. With few studies
    the interval is much wider, which is the point of the adjustment.
    """
    k = len(studies)
    if k < 2:
        return None
    ws = [1.0 / (s["var"] + tau2) for s in studies]
    sum_ws = sum(ws)
    y = sum(w * s["y"] for w, s in zip(ws, studies)) / sum_ws
    if k > 2:
        spread = sum(w * (s["y"] - y) ** 2 for w, s in zip(ws, studies)) / ((k - 1) * sum_ws)
    else:
        spread = 1.0 / sum_ws
    se = math.sqrt(spread)
    t = t95(k - 1)
    return {
        "estimate": back_transform(y, measure),
        "ci_low": back_transform(y - t * se, measure),
        "ci_high": back_transform(y + t * se, measure),
        "se": se,
        "df": k - 1,
        "t": t,
        "note": "Knapp-Hartung adjusted interval; same point estimate as DerSimonian-Laird",
    }


def egger(studies):
    """Egger's test for small-study effects.

    An unweighted regression of the standardised effect (effect / SE) on
    precision (1 / SE), as Egger described it. The intercept is the reported
    bias; a slope far from zero is the signal. It cannot tell you that a
    funnel plot is asymmetric for a real reason, and below ten studies it has
    very little power, so a non-significant result proves nothing.
    """
    k = len(studies)
    if k < 3:
        return {"error": "Egger's test needs at least three studies", "k": k}
    p = [1.0 / s["se"] for s in studies]
    z = [s["y"] / s["se"] for s in studies]
    n = float(k)
    mean_p = sum(p) / n
    mean_z = sum(z) / n
    sxx = sum((pi - mean_p) ** 2 for pi in p)
    if sxx == 0:
        return {"error": "all studies have the same precision, so the test cannot be run", "k": k}
    slope = sum((pi - mean_p) * (zi - mean_z) for pi, zi in zip(p, z)) / sxx
    intercept = mean_z - slope * mean_p
    residuals = [zi - (intercept + slope * pi) for pi, zi in zip(p, z)]
    df = k - 2
    sigma2 = sum(r * r for r in residuals) / df
    se_slope = math.sqrt(sigma2 / sxx) if sxx > 0 else float("inf")
    se_intercept = math.sqrt(sigma2 * (1.0 / n + mean_p ** 2 / sxx))
    t = slope / se_slope if se_slope else 0.0
    return {
        "k": k,
        "intercept": intercept,
        "intercept_se": se_intercept,
        "slope": slope,
        "slope_se": se_slope,
        "t": t,
        "df": df,
        "p_value": t_two_sided_p(t, df),
        "low_power": k < 10,
        "note": ("below ten studies this test has little power, so a p value above 0.05 does not "
                 "show that there is no small-study effect"),
    }
