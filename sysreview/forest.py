"""A forest plot written as SVG, with no dependencies.

The plot shows what the numbers in the result already say: each study with its
confidence interval, boxes sized by its weight in the random-effects model, and
the pooled diamond. It draws nothing the result does not contain.
"""

import math

from .stats import Z_95, back_transform

RATIO_MEASURES = ("OR", "RR", "HR", "IRR", "POR")


def _xml(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def forest_svg(result, width=900, row_height=30):
    """An SVG forest plot. No dependencies, no images, just text and lines."""
    studies = result.get("studies", [])
    k = len(studies)
    top = 70
    height = top + max(k, 1) * row_height + 140
    left = 250
    right = width - 215
    measure = result.get("measure", "")
    lines = []
    lines.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
                 'viewBox="0 0 %d %d" font-family="Helvetica, Arial, sans-serif" font-size="12">'
                 % (width, height, width, height))
    lines.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    lines.append('<text x="12" y="26" font-size="15" font-weight="bold">%s</text>'
                 % _xml(result.get("label") or "Forest plot"))
    lines.append('<text x="12" y="46" fill="#555">%s, random-effects model</text>' % _xml(measure))
    if not studies:
        lines.append('<text x="12" y="%d" fill="#a00">nothing to plot</text>' % (top + 10))
        lines.append("</svg>")
        return "\n".join(lines)

    lows = [back_transform(s["y"] - Z_95 * s["se"], measure) for s in studies]
    highs = [back_transform(s["y"] + Z_95 * s["se"], measure) for s in studies]
    lo = min(lows)
    hi = max(highs)
    if result.get("random"):
        lo = min(lo, result["random"]["ci_low"])
        hi = max(hi, result["random"]["ci_high"])
    if hi <= lo:
        hi = lo + 1.0
    pad = (hi - lo) * 0.05
    lo -= pad
    hi += pad
    null = 1.0 if measure.upper() in RATIO_MEASURES else 0.0

    def x_of(value):
        span = hi - lo
        if span == 0:
            return left
        return left + (value - lo) / span * (right - left)

    weights = {w["study"]: w["weight_percent"] for w in result.get("weights", [])}
    max_weight = max(weights.values()) if weights else 1.0

    axis_y = top + k * row_height + 18
    lines.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333"/>' % (left, axis_y, right, axis_y))
    for step in range(5):
        value = lo + (hi - lo) * step / 4.0
        x = x_of(value)
        lines.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#333"/>' % (x, axis_y, x, axis_y + 5))
        lines.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#333">%.3g</text>'
                     % (x, axis_y + 19, value))
    lines.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#999" stroke-dasharray="4 3"/>'
                 % (x_of(null), top - 8, x_of(null), axis_y))

    for index, study in enumerate(studies):
        y = top + index * row_height + row_height / 2.0
        low = back_transform(study["y"] - Z_95 * study["se"], measure)
        high = back_transform(study["y"] + Z_95 * study["se"], measure)
        estimate = study["effect"]
        weight = weights.get(study["study"], 1.0)
        size = 4 + 12 * math.sqrt(max(weight, 0.0) / max(max_weight, 1e-9))
        lines.append('<text x="12" y="%.1f" dominant-baseline="middle">%s</text>'
                     % (y, _xml(study["study"][:34])))
        lines.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1.2"/>'
                     % (x_of(low), y, x_of(high), y))
        lines.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#1f4e79"/>'
                     % (x_of(estimate) - size / 2, y - size / 2, size, size))
        lines.append('<text x="%d" y="%.1f" dominant-baseline="middle" fill="#333">%.3g (%.3g to %.3g)</text>'
                     % (right + 14, y, estimate, low, high))

    if result.get("random"):
        block = result["random"]
        y = top + k * row_height + 62
        lines.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="#a33"/>' % (
            x_of(block["ci_low"]), y, x_of(block["estimate"]), y - 9,
            x_of(block["ci_high"]), y, x_of(block["estimate"]), y + 9))
        lines.append('<text x="12" y="%.1f" dominant-baseline="middle" font-weight="bold">Pooled (random)</text>' % y)
        lines.append('<text x="%d" y="%.1f" dominant-baseline="middle" font-weight="bold">%.3g (%.3g to %.3g)</text>'
                     % (right + 14, y, block["estimate"], block["ci_low"], block["ci_high"]))
        het = result["heterogeneity"]
        lines.append('<text x="12" y="%.1f" fill="#555">I-squared %.1f%%, tau %.3g, Q p = %.3f</text>'
                     % (y + 34, het["i_squared"], het["tau"], het["q_p_value"]))
    lines.append("</svg>")
    return "\n".join(lines)
