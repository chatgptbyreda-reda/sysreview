"""A funnel plot written as SVG, with no dependencies.

The x axis is the study effect, the y axis is precision (1 / standard error),
so the most precise studies sit at the top. The dashed lines are the funnel a
set of studies with no small-study effect would scatter inside, drawn around
the pooled estimate. Asymmetry is for the author to interpret; the plot does
not label a study as missing or a result as biased.
"""

import math

from .stats import Z_95, back_transform

RATIO_MEASURES = ("OR", "RR", "HR", "IRR", "POR")


def _xml(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


LABEL_WIDTH = 6.0


def _place_label(placed, x, y, text, bottom):
    """Keep two study labels off each other.

    A label sits to the right of its point. When it would land on one already
    placed, it drops a line; when there is no room left below the plot it goes
    above the point instead. Returns the (x, y) to draw the label at.
    """
    width = LABEL_WIDTH * len(text)

    def collides(candidate_y):
        for other_x, other_y, other_width in placed:
            if (abs(candidate_y - other_y) < 11
                    and x < other_x + other_width and other_x < x + width):
                return True
        return False

    for step in range(8):
        for candidate_y in (y + 11 * step, y - 11 * (step + 1)):
            if candidate_y > bottom - 2:
                continue
            if not collides(candidate_y):
                return x, candidate_y
    return x, y


def funnel_svg(result, width=760, height=540):
    """An SVG funnel plot of the studies in a pool() result."""
    studies = result.get("studies", [])
    measure = result.get("measure", "")
    pooled = (result.get("random") or {}).get("estimate")
    left = 90
    right = width - 40
    top = 70
    bottom = height - 60
    lines = []
    lines.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
                 'viewBox="0 0 %d %d" font-family="Helvetica, Arial, sans-serif" font-size="12">'
                 % (width, height, width, height))
    lines.append('<rect width="100%" height="100%" fill="#ffffff"/>')
    lines.append('<text x="12" y="26" font-size="15" font-weight="bold">%s</text>'
                 % _xml(result.get("label") or "Funnel plot"))
    lines.append('<text x="12" y="46" fill="#555">%s, precision against effect</text>' % _xml(measure))
    if not studies or pooled is None:
        lines.append('<text x="12" y="%d" fill="#a00">nothing to plot</text>' % (top + 10))
        lines.append("</svg>")
        return "\n".join(lines)

    effects = [s["effect"] for s in studies]
    precisions = [1.0 / s["se"] for s in studies]
    max_precision = max(precisions)
    # the funnel is widest at the bottom, where precision is lowest
    widest = Z_95 * max(s["se"] for s in studies)
    lo = min(min(effects), pooled - widest)
    hi = max(max(effects), pooled + widest)
    if hi <= lo:
        hi = lo + 1.0
    pad = (hi - lo) * 0.08
    lo -= pad
    hi += pad

    def x_of(value):
        return left + (value - lo) / (hi - lo) * (right - left)

    def y_of(precision):
        if max_precision <= 0:
            return bottom
        return bottom - (precision / max_precision) * (bottom - top)

    # axes
    lines.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333"/>' % (left, bottom, right, bottom))
    lines.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333"/>' % (left, top, left, bottom))
    lines.append('<text x="%d" y="%d" text-anchor="middle" fill="#333">%s</text>'
                 % ((left + right) / 2, bottom + 34, _xml(measure or "effect")))
    lines.append('<text x="%d" y="%d" text-anchor="middle" fill="#333" transform="rotate(-90 %d %d)">'
                 'precision (1 / standard error)</text>'
                 % (24, (top + bottom) / 2, 24, (top + bottom) / 2))
    for step in range(5):
        value = lo + (hi - lo) * step / 4.0
        x = x_of(value)
        lines.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#333"/>' % (x, bottom, x, bottom + 5))
        lines.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#333">%.3g</text>'
                     % (x, bottom + 19, value))

    for step in range(5):
        precision = max_precision * step / 4.0
        y = y_of(precision)
        lines.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#333"/>' % (left - 5, y, left, y))
        lines.append('<text x="%d" y="%.1f" text-anchor="end" dominant-baseline="middle" fill="#333">%.3g</text>'
                     % (left - 9, y, precision))

    # the funnel, drawn only where it is inside the plotted effect range
    steps = 60
    left_points = []
    right_points = []
    for index in range(steps + 1):
        precision = max_precision * index / float(steps)
        if precision <= 0:
            continue
        se = 1.0 / precision
        y = y_of(precision)
        low = pooled - Z_95 * se
        high = pooled + Z_95 * se
        if low >= lo:
            left_points.append((x_of(low), y))
        if high <= hi:
            right_points.append((x_of(high), y))
    if len(left_points) > 1:
        lines.append('<polyline points="%s" fill="none" stroke="#999" stroke-dasharray="5 4"/>'
                     % " ".join("%.1f,%.1f" % p for p in left_points))
    if len(right_points) > 1:
        lines.append('<polyline points="%s" fill="none" stroke="#999" stroke-dasharray="5 4"/>'
                     % " ".join("%.1f,%.1f" % p for p in right_points))
    lines.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="#a33" stroke-width="1.2"/>'
                 % (x_of(pooled), top, x_of(pooled), bottom))

    placed = []
    for study in studies:
        x = x_of(study["effect"])
        y = y_of(1.0 / study["se"])
        lines.append('<circle cx="%.1f" cy="%.1f" r="4.5" fill="#1f4e79"/>' % (x, y))
        name = study["study"][:28]
        label_x, label_y = _place_label(placed, x + 8, y + 4, name, bottom)
        placed.append((label_x, label_y, LABEL_WIDTH * len(name)))
        lines.append('<text x="%.1f" y="%.1f" fill="#333" font-size="11">%s</text>'
                     % (label_x, label_y, _xml(name)))

    lines.append('<text x="%.1f" y="%d" text-anchor="middle" fill="#a33">pooled %.3g</text>'
                 % (x_of(pooled), top - 8, pooled))
    lines.append('<text x="12" y="%d" fill="#555">dashed lines: where 95%% of studies would fall '
                 'with no small-study effect</text>' % (height - 10))
    lines.append("</svg>")
    return "\n".join(lines)
