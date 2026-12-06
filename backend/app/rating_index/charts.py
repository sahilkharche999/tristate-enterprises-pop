"""Flat inline SVG charts for the Rating Index PDF. Pure functions, strings out."""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Mapping, Sequence
from xml.sax.saxutils import escape

from .metrics import BANDS

FONT = "Helvetica Neue, Helvetica, Liberation Sans, Arial, sans-serif"
INK = "#1d1d1f"
MUTED = "#6b6b6b"
GRID = "#e3e3e3"
# Validated as a set: distinct hue and lightness, so the bars still separate in black and white.
SERIES = ("#1f4f8f", "#4fa3e0", "#e0782f")
# One blue, oldest year lightest. Validated as an ordinal ramp; the newest year is SERIES[0].
YEARS = ("#84b9f3", "#519ced", "#257de0", "#1b64be", SERIES[0])
BAND_COLORS = {
    "Excellent": "#2e8b3d",
    "Very Good": "#8cc63f",
    "Good": "#f2c230",
    "Fair": "#ef8a2f",
    "Poor": "#d64545",
    "Below Poor": "#a6a6a6",
}


def _svg(width: int, height: int, body: Sequence[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" font-family="{FONT}">' + "".join(body) + "</svg>"
    )


def _text(x: float, y: float, value: object, size: float = 11, anchor: str = "middle",
          fill: str = INK, weight: str = "normal", extra: str = "") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
        f'font-weight="{weight}"{extra}>{escape(str(value))}</text>'
    )


def _bar(x: float, w: float, y_from: float, y_to: float, fill: str) -> str:
    """A bar from the baseline y_from to y_to, rounded only at the data end."""
    if abs(y_to - y_from) < 0.5:
        return ""
    r = min(3.0, w / 2, abs(y_to - y_from))
    down = y_to > y_from  # a negative value grows down from the zero line
    s = 1 if down else -1
    end = y_to - s * r
    return (
        f'<path d="M{x:.1f},{y_from:.1f} V{end:.1f} Q{x:.1f},{y_to:.1f} {x + r:.1f},{y_to:.1f} '
        f'H{x + w - r:.1f} Q{x + w:.1f},{y_to:.1f} {x + w:.1f},{end:.1f} V{y_from:.1f} Z" fill="{fill}"/>'
    )


def gauge(total: int, band: str) -> str:
    width, height = 420, 300
    cx, cy, radius, thick = 210, 205, 150, 30

    def point(value: float, r: float) -> tuple[float, float]:
        theta = math.pi * (1 - value / 1000)
        return cx + r * math.cos(theta), cy - r * math.sin(theta)

    body = []
    tops = [1000] + [cutoff for cutoff, _ in BANDS[:-1]]
    for (cutoff, label), top in zip(BANDS, tops):
        x1, y1 = point(cutoff + 2, radius)
        x2, y2 = point(top - 2, radius)
        body.append(
            f'<path d="M{x1:.1f},{y1:.1f} A{radius},{radius} 0 0 1 {x2:.1f},{y2:.1f}" fill="none" '
            f'stroke="{BAND_COLORS[label]}" stroke-width="{thick}"/>'
        )
    for value in range(0, 1001, 100):
        x1, y1 = point(value, radius + thick / 2 + 2)
        x2, y2 = point(value, radius + thick / 2 + 8)
        lx, ly = point(value, radius + thick / 2 + 24)
        body.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{MUTED}" stroke-width="1.2"/>')
        body.append(_text(lx, ly + 4, f"{value:,}", size=11, fill=MUTED))
    nx, ny = point(max(0, min(total, 1000)), radius - thick / 2 - 6)
    body.append(f'<line x1="{cx}" y1="{cy}" x2="{nx:.1f}" y2="{ny:.1f}" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>')
    body.append(f'<circle cx="{cx}" cy="{cy}" r="9" fill="{INK}"/>')
    body.append(_text(cx, cy + 50, total, size=34, weight="bold"))
    body.append(_text(cx, cy + 78, band, size=16, fill=MUTED, weight="bold"))
    return _svg(width, height, body)


def _nice_step(span: float, count: int = 5) -> float:
    raw = span / count
    magnitude = 10 ** math.floor(math.log10(raw))
    return next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1_000_000:
        return f"{sign}${value / 1_000_000:g}M"
    if value >= 1_000:
        return f"{sign}${value / 1_000:g}K"
    return f"{sign}${value:g}"


def projection(rows: Sequence[Mapping[str, object]]) -> str:
    """Rows carry year, start_reserves, component_liability, surplus, and score."""
    width, height = 700, 340
    left, right, top, bottom = 64, 62, 30, 72  # top fits the label box drawn above a score of 1000
    plot_w, plot_h = width - left - right, height - top - bottom
    keys = ("start_reserves", "component_liability", "surplus")
    values = [float(Decimal(str(row[k]))) for row in rows for k in keys]
    lo, hi = min(0.0, *values), max(0.0, *values)
    step = _nice_step((hi - lo) or 1000.0)
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    hi = max(hi, lo + step)  # every value is 0

    def y_money(v: float) -> float:
        return top + plot_h * (hi - v) / (hi - lo)

    scores = [int(row["score"]) for row in rows]
    s_lo = max(0, (min(scores) - 50) // 100 * 100)
    s_step = 50 if 1000 - s_lo <= 300 else 100 if 1000 - s_lo <= 600 else 200
    s_lo = s_lo // s_step * s_step

    def y_score(v: float) -> float:
        return top + plot_h * (1000 - v) / (1000 - s_lo)

    body = []
    tick = lo
    while tick <= hi + step / 2:
        y = y_money(tick)
        body.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(left - 8, y + 4, _money(tick), size=10, anchor="end", fill=MUTED))
        tick += step
    for value in range(s_lo, 1001, s_step):
        body.append(_text(left + plot_w + 8, y_score(value) + 4, f"{value:,}", size=10, anchor="start", fill=MUTED))
    body.append(
        _text(width - 8, top + plot_h / 2, "Projected Score", size=10, fill=MUTED,
              extra=f' transform="rotate(90 {width - 8} {top + plot_h / 2:.1f})"')
    )
    zero = y_money(0)
    group = plot_w / len(rows)
    bar_w = min(16.0, group * 0.24)
    centers = []
    for index, row in enumerate(rows):
        center = left + group * (index + 0.5)
        centers.append(center)
        start = center - (bar_w * 3 + 4) / 2
        for slot, key in enumerate(keys):
            value = float(Decimal(str(row[key])))
            body.append(_bar(start + slot * (bar_w + 2), bar_w, zero, y_money(value), SERIES[slot]))
        body.append(_text(center, top + plot_h + 18, row["year"], size=10, fill=MUTED))
    body.append(f'<line x1="{left}" y1="{zero:.1f}" x2="{left + plot_w}" y2="{zero:.1f}" stroke="{MUTED}" stroke-width="1"/>')
    points = " ".join(f"{x:.1f},{y_score(s):.1f}" for x, s in zip(centers, scores))
    body.append(f'<polyline points="{points}" fill="none" stroke="{INK}" stroke-width="2"/>')
    for x, score in zip(centers, scores):
        y = y_score(score)
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
        body.append(f'<rect x="{x - 15:.1f}" y="{y - 22:.1f}" width="30" height="14" rx="2" fill="#ffffff" opacity="0.9"/>')
        body.append(_text(x, y - 11, score, size=10, weight="bold"))
    legend = (("Start of Year Reserves", SERIES[0]), ("Component Liability", SERIES[1]),
              ("Surplus/Deficit", SERIES[2]), ("Projected Score", None))
    x, y = left + 10, height - 22
    for label, color in legend:
        if color:
            body.append(f'<rect x="{x}" y="{y - 9}" width="12" height="10" rx="2" fill="{color}"/>')
        else:
            body.append(f'<line x1="{x - 2}" y1="{y - 4}" x2="{x + 14}" y2="{y - 4}" stroke="{INK}" stroke-width="2"/>')
            body.append(f'<circle cx="{x + 6}" cy="{y - 4}" r="3.5" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
        body.append(_text(x + 18, y, label, size=10.5, anchor="start"))
        x += 18 + len(label) * 6 + 26
    return _svg(width, height, body)


def category_bars(groups: Sequence[tuple[object, Sequence[int]]], years: Sequence[object] = ()) -> str:
    """One group per (label, percents): a category's years, one bar each, or the categories with a bar per year.

    `years` names the bars in each group, oldest first. A lone bar is labelled with its percent;
    grouped bars get a legend instead, and the report's text gives their values."""
    width, height = 620, 250 if len(years) < 2 else 272
    left, right, top, bottom = 52, 16, 22, 34 if len(years) < 2 else 56
    plot_w, plot_h = width - left - right, height - top - bottom
    colors = YEARS[-max(len(years), 1):]

    def y(percent: float) -> float:
        return top + plot_h * (100 - percent) / 100

    body = []
    for percent in range(0, 101, 20):
        body.append(f'<line x1="{left}" y1="{y(percent):.1f}" x2="{left + plot_w}" y2="{y(percent):.1f}" stroke="{GRID}" stroke-width="1"/>')
        body.append(_text(left - 8, y(percent) + 4, f"{percent}%", size=10, anchor="end", fill=MUTED))
    group = plot_w / max(len(groups), 1)
    for index, (label, percents) in enumerate(groups):
        center = left + group * (index + 0.5)
        bar_w = min(64.0, group * 0.55) if len(percents) == 1 else min(20.0, group * 0.8 / len(percents) - 2)
        start = center - (len(percents) * (bar_w + 2) - 2) / 2
        for slot, percent in enumerate(percents):
            body.append(_bar(start + slot * (bar_w + 2), bar_w, y(0), y(percent), colors[slot]))
        if len(percents) == 1:
            body.append(_text(center, y(percents[0]) - 6, f"{percents[0]}%", size=11, weight="bold"))
        body.append(_text(center, top + plot_h + 18, label, size=11, fill=MUTED))
    body.append(f'<line x1="{left}" y1="{y(0):.1f}" x2="{left + plot_w}" y2="{y(0):.1f}" stroke="{MUTED}" stroke-width="1"/>')
    x = left + plot_w / 2 - len(years) * 30
    for year, color in zip(years if len(years) > 1 else (), colors):
        body.append(f'<rect x="{x:.1f}" y="{height - 19}" width="12" height="10" rx="2" fill="{color}"/>')
        body.append(_text(x + 18, height - 10, year, size=10.5, anchor="start"))
        x += 60
    return _svg(width, height, body)
