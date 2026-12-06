"""Render the Rating Index report PDF from the rating-index GET body."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from pathlib import Path
from typing import Any, Mapping, Optional

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

from app.disclosure_package.render import _deny_url_fetcher

from . import charts
from . import copy as text
from .metrics import BANDS

TEMPLATES_DIR = Path(__file__).parent / "templates"
_COUNT = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def _whole(value: Any) -> int:
    return int(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _number(value: Any) -> str:
    return f"{_whole(value):,}"


def _long_date(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _band_rows() -> list[tuple[int, int, str]]:
    tops = [1000] + [cutoff - 1 for cutoff, _ in BANDS[:-1]]
    return [(cutoff, top, label) for (cutoff, label), top in zip(BANDS, tops)]


def _losses(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Metrics that lost points this year, most points lost first, then in the doc's order."""
    points = payload["result"]["metric_points"]
    lost = []
    for metric in payload["metrics"]:
        if metric["kind"] == "progress":
            continue  # a bonus the HOA did not earn, not a loss
        missing = Decimal(metric["max_points"]) - Decimal(points[metric["id"]])
        if missing > 0:
            lost.append({"metric": metric, "lost": missing, "copy": text.METRIC_COPY[metric["id"]]})
    return sorted(lost, key=lambda item: -item["lost"])


def _unique(values) -> list:
    return list(dict.fromkeys(values))


def _context(payload: Mapping[str, Any], generated_on: date, history: Mapping[int, Mapping[str, int]]) -> dict[str, Any]:
    result = payload["result"]
    year = payload["year"]
    labels = {c["id"]: c["label"] for c in payload["categories"]}
    percents = {cid: int(result["categories"][cid]["percent"]) for cid in labels}
    # A percent rounds 299 of 300 up to 100, so only the score says whether a category is at the top.
    top = {cid: result["categories"][cid]["score"] == result["categories"][cid]["max"] for cid in labels}
    yearly = {**history, year: percents}
    rated_years = sorted(yearly)
    span = f"{rated_years[0]}–{rated_years[-1]}" if len(rated_years) > 1 else str(year)
    losses = _losses(payload)

    negatives = []
    for item in losses:
        if item["copy"].headline not in [n.headline for n in negatives]:
            negatives.append(item["copy"])
    negatives = negatives[:2]
    advisories = _unique(item["copy"].advisory for item in losses if item["copy"].advisory)
    positives = [text.POSITIVES[cid] for cid in text.POSITIVES if top[cid]][:3]

    to_improve = sorted((cid for cid in labels if not top[cid]), key=lambda cid: percents[cid])
    improvement = text.IMPROVEMENT.format(total=result["total"], band=result["band"])
    names = _join([labels[cid] for cid in to_improve]) if to_improve else ""
    if not to_improve:
        improvement += text.IMPROVE_NONE
    elif len(to_improve) == 1:
        improvement += text.IMPROVE_ONE.format(names=names)
    else:
        improvement += text.IMPROVE_MANY.format(count=_COUNT[len(to_improve)], names=names)

    weakest = max(labels, key=lambda cid: result["categories"][cid]["max"] - result["categories"][cid]["score"])
    if top[weakest]:
        conclusion = text.CONCLUSION_TOP
    else:
        lead = text.CONCLUSION_LEAD if weakest == "reserve" else text.CONCLUSION_WEAKEST
        conclusion = lead.format(label=labels[weakest]) + text.CONCLUSION[weakest]

    def by_year(cid: str) -> Markup:
        return Markup(charts.category_bars([(y, [yearly[y][cid]]) for y in rated_years]))

    sections = []
    for cid in to_improve:
        reasons = _unique(item["copy"].reason for item in losses if item["metric"]["category"] == cid)
        sections.append({
            "label": labels[cid],
            "reasons": reasons or [text.CATEGORY_HISTORY_REASON],
            "chart": by_year(cid),
        })
    appendix = [{"label": labels[cid], "chart": by_year(cid)} for cid in labels if top[cid]]

    rows = payload["projection"]
    projection = None
    if rows:
        trend = "improve" if Decimal(rows[-1]["surplus"]) >= Decimal(rows[0]["surplus"]) else "decline"
        years = _COUNT[len(rows)] if len(rows) <= 10 else str(len(rows))
        table = [
            (label, [_number(row[key]) for row in rows])
            for label, key in (
                ("Start of Year Reserves", "start_reserves"),
                ("Component Liability", "component_liability"),
                ("Expenses", "expenses"),
                ("Interest", "interest"),
                ("Reserve Account Allocation", "allocation"),
                ("Surplus/Deficit", "surplus"),
                ("Surplus/Deficit per Unit", "surplus_per_unit"),
                ("Projected Score", "score"),
            )
        ]
        projection = {
            "intro": text.PROJECTION_INTRO.format(trend=trend, years=years),
            "table_intro": text.PROJECTION_TABLE_INTRO.format(years=len(rows)),
            "span": f"{rows[0]['year']}-{rows[-1]['year']}",
            "years": [row["year"] for row in rows],
            "table": table,
            "chart": Markup(charts.projection(rows)),
        }

    overview = payload["report"]["overview"] or ""
    return {
        "text": text,
        "hoa": payload["hoa"],
        "year": year,
        "span": span,
        "several_years": len(rated_years) > 1,
        "date": _long_date(generated_on),
        "copyright": text.FOOTER_COPYRIGHT.format(year=generated_on.year),
        "prepared_for": payload["report"]["prepared_for"] or "",
        "overview": [p.strip() for p in overview.split("\n\n") if p.strip()],
        "total": result["total"],
        "band": result["band"],
        "band_rows": _band_rows(),
        "gauge": Markup(charts.gauge(result["total"], result["band"])),
        "positives": positives,
        "negatives": negatives,
        "advisories": advisories,
        "rating_paragraphs": [
            text.CATEGORY_RATING[cid] + text.CATEGORY_SCORE.format(percent=percents[cid]) for cid in text.RATING_ORDER
        ],
        "projection": projection,
        "specifics_chart": Markup(charts.category_bars([(labels[cid], [yearly[y][cid] for y in rated_years]) for cid in labels], rated_years)),
        "improvement": improvement,
        "sections": sections,
        "conclusion": conclusion,
        "appendix": appendix,
        "count_word": _COUNT,
    }


def render_report(
    payload: Mapping[str, Any], *, generated_on: date, history: Optional[Mapping[int, Mapping[str, int]]] = None
) -> bytes:
    """`history` holds the category percents of earlier saved years, which the category charts add as bars."""
    from weasyprint import HTML

    html = _env.get_template("report.html").render(**_context(payload, generated_on, history or {}))
    buf = BytesIO()
    HTML(string=html, base_url=str(TEMPLATES_DIR), url_fetcher=_deny_url_fetcher).write_pdf(target=buf)
    return buf.getvalue()
