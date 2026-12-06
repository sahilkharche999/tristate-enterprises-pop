"""Render the Rating Index PDF from contract-shaped payloads and read it as a reader would."""

import re
from datetime import date
from decimal import Decimal as D
from io import BytesIO

from pypdf import PdfReader

from app.rating_index import charts
from app.rating_index.engine import PlanYear, project, score_year
from app.rating_index.metrics import CATEGORIES, METRICS
from app.rating_index.report import render_report

GENERATED_ON = date(2026, 12, 7)

# Sample page 6, start reserves, component liability, interest, allocation; expenses are 55,000.
SAMPLE_PLAN = [
    PlanYear(2026 + i, D(start), D(liability), D(55000), D(interest), D(allocation))
    for i, (start, liability, interest, allocation) in enumerate([
        (390000, 500000, 3900, 143000),
        (481900, 558500, 4819, 148005),
        (579724, 597765, 5797, 153185),
        (683706, 635064, 6837, 158547),
        (794090, 670220, 7941, 164096),
        (911127, 703039, 9111, 169839),
        (1035077, 733313, 10351, 175784),
        (1166212, 760811, 11662, 181936),
        (1304810, 785284, 13048, 188304),
        (1451161, 806460, 14512, 194894),
    ])
]
LITIGATION_SINCE_2021 = [{"property": D(10)}] * 4  # 2022 back to 2025, newest first


def _json(value):
    return str(value) if isinstance(value, D) else value


def build_payload(answers, *, plan=(), units=46, history=(), year=2026, prepared_for="", overview=""):
    """The GET /hoa/{id}/rating-index body, built with the real engine."""
    result = score_year(year, answers, list(history))
    rows = project(answers, plan, units, list(history)) if plan else []
    return {
        "hoa": {"id": 10, "name": "Old Mill Homeowners Association", "city": "Mountain View", "units": units},
        "year": year,
        "version_int": 1,
        "categories": [{"id": c.id, "label": c.label, "max": c.max} for c in CATEGORIES],
        "metrics": [
            {
                "id": m.id, "category": m.category, "label": m.label, "question": m.question,
                "max_points": str(m.max_points), "punitive": m.punitive, "kind": m.kind,
                "answer_key": m.answer_key, "full_when": m.full_when,
                "table": [[str(a), str(b)] for a, b in m.table], "default": _json(m.default),
            }
            for m in METRICS
        ],
        "answers": {key: {"value": _json(value), "source": "manager", "note": None} for key, value in answers.items()},
        "unconfirmed": [],
        "budget_data": {"available": bool(rows), "reason": None if rows else "No budget"},
        "result": {
            "year": year, "total": result.total, "band": result.band,
            "categories": {
                cid: {"score": s.score, "max": s.max, "percent": s.percent} for cid, s in result.categories.items()
            },
            "metric_points": {mid: str(points) for mid, points in result.metric_points.items()},
        },
        "projection": [
            {
                "year": r.plan.year, "start_reserves": str(r.plan.start_reserves),
                "component_liability": str(r.plan.component_liability), "expenses": str(r.plan.expenses),
                "interest": str(r.plan.interest), "allocation": str(r.plan.allocation),
                "percent_funded": str(r.percent_funded), "surplus": str(r.surplus),
                "surplus_per_unit": str(r.surplus_per_unit), "score": r.score,
            }
            for r in rows
        ],
        "report": {"prepared_for": prepared_for, "overview": overview},
    }


def sample_like_payload():
    return build_payload(
        {"prop_litigation": True, "res_funding": D("78.0")},
        plan=SAMPLE_PLAN,
        history=LITIGATION_SINCE_2021,
        prepared_for="Board of Directors",
        overview="Old Mill Homeowners Association is a professionally managed HOA located in Mountain View, CA.",
    )


def _pages(pdf: bytes) -> list[str]:
    return [" ".join(page.extract_text().split()) for page in PdfReader(BytesIO(pdf)).pages]


def _page(pages, heading):
    return next(p for p in pages if heading in p)


def test_sample_like_report_reads_like_the_sample():
    payload = sample_like_payload()
    result = payload["result"]
    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    assert "Prepared For Board of Directors" in pages[0]
    assert "December 7, 2026" in pages[0]
    assert "Copyright © 2026, Rating Index Inc." in pages[1]

    scoring = _page(pages, "This HOA's Rating")
    assert f"the aggregate rating for this HOA is: {result['total']}" in scoring
    assert result["band"] in scoring

    rating = _page(pages, "Rating The overall score")
    for cid, phrase in [
        ("visual", "The Visual category"),
        ("property", "The Property Characteristics category"),
        ("operating", "The Operating category"),
        ("administrative", "The Administrative category"),
        ("reserve", "The Reserve category"),
    ]:
        percent = re.search(re.escape(phrase) + r".*?in this category is: (\d+)%", rating).group(1)
        assert int(percent) == result["categories"][cid]["percent"]

    projection = _page(pages, "The following table details")
    header = projection.split("The following table details a 10-year, reserve projection analysis:", 1)[1]
    assert header.split("Start of Year Reserves")[0].split() == [str(y) for y in range(2026, 2036)]
    assert "Surplus/Deficit -110,000 -76,600" in projection
    assert "Surplus/Deficit per Unit -2,391 -1,665" in projection


def test_category_at_100_is_in_the_appendix_not_its_own_section():
    payload = sample_like_payload()
    assert payload["result"]["categories"]["visual"]["percent"] == 100
    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    improvement = pages.index(_page(pages, "Improvement A rating of"))
    conclusion = pages.index(_page(pages, "Conclusion The biggest"))
    sections, appendix = pages[improvement + 1:conclusion], " ".join(pages[conclusion:])
    assert "Visual Category" in appendix
    assert "Property Category" not in appendix
    assert any("Property Category" in p for p in sections)
    assert not any("Visual Category" in p for p in sections)


def test_empty_projection_prints_the_missing_budget_line():
    payload = build_payload({"prop_litigation": True, "res_funding": D("78.0")})
    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    analysis = _page(pages, "Reserve Projection Analysis")
    assert "A reserve projection needs this HOA's budget and reserve study." in analysis
    assert "Start of Year Reserves" not in analysis
    assert "Prepared For" not in pages[0]


def _projection_rows(plan, answers):
    return build_payload(answers, plan=plan)["projection"]


def test_a_1000_score_label_sits_inside_the_projection_chart():
    plan = [PlanYear(2026 + i, D(200000 + 20000 * i), D(180000), D(10000), D(2000), D(30000)) for i in range(10)]
    rows = _projection_rows(plan, {"res_funding": D(100)})
    assert rows[0]["score"] == 1000
    svg = charts.projection(rows)

    boxes = [float(y) for y in re.findall(r'<rect x="[^"]+" y="([^"]+)" width="30"', svg)]
    labels = [(float(y), float(size)) for y, size in re.findall(r'<text x="[^"]+" y="([^"]+)" font-size="([^"]+)"', svg)]
    assert len(boxes) == 10
    assert min(boxes) >= 0
    assert all(y - size >= 0 for y, size in labels)


def test_an_all_zero_reserve_plan_still_renders():
    plan = [PlanYear(2026 + i, D(0), D(0), D(0), D(0), D(0)) for i in range(10)]
    payload = build_payload({"res_funding": D(0)}, plan=plan)

    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    assert "Reserve Projection Analysis" in _page(pages, "The following table details")


def test_a_250_character_name_keeps_the_cover_on_one_page():
    payload = build_payload({"res_funding": D(78)}, prepared_for=(
        "The Honorable Board of Directors, Finance Committee, Reserve Study Task Force, "
        "and Prospective Buyers & Institutional Mortgage Underwriters of Northern California"
    ))
    payload["hoa"]["name"] = ("The Grand Estates at Mountain View Valley Commons Master Homeowners Community " * 4)[:250]
    payload["hoa"]["city"] = "Mountain View, Santa Clara County, California 94040"

    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    assert "Copyright © 2026, Rating Index Inc. All Rights Reserved" in pages[0]
    assert pages[1].startswith("Legal Disclaimer")


def test_one_point_short_of_the_max_is_not_a_top_score():
    payload = build_payload({"res_funding": D("99.5")})
    assert payload["result"]["categories"]["reserve"] == {"score": 299, "max": 300, "percent": 100}

    pages = _pages(render_report(payload, generated_on=GENERATED_ON))

    assert "Reserves are well funded" not in _page(pages, "Report Insights")
    assert "The one category in this rating that can be improved is: Reserve." in _page(pages, "Improvement A rating of")
    improvement = pages.index(_page(pages, "Improvement A rating of"))
    conclusion = pages.index(_page(pages, "Conclusion "))
    assert any("Reserve Category" in p for p in pages[improvement + 1:conclusion])
    assert "Reserve Category" not in " ".join(pages[conclusion:])
    assert "The biggest contributor to the RII score is the Reserve category." in pages[conclusion]


def test_factor_headings_count_and_the_conclusion_names_the_weakest_category():
    one_loss = _pages(render_report(build_payload({"res_funding": D(100), "prop_litigation": True}), generated_on=GENERATED_ON))
    insights = _page(one_loss, "Report Insights")
    assert "Top Three Factors Positively Affecting Score:" in insights
    assert "Top Factor Affecting Score:" in insights
    conclusion = _page(one_loss, "Conclusion ")
    assert "The Property category lost the most points in this rating." in conclusion
    assert "biggest contributor" not in conclusion

    one_top = build_payload({"res_funding": D(78), "prop_litigation": True, "adm_bylaws": False, "op_insurance": False})
    insights = _page(_pages(render_report(one_top, generated_on=GENERATED_ON)), "Report Insights")
    assert "Top Factor Positively Affecting Score:" in insights
    assert "Top Two Factors Affecting Score:" in insights


def test_the_reserve_allocation_advisory_does_not_repeat_the_funding_one():
    payload = build_payload({"res_funding": D(46), "op_reserve_allocation": False})
    advisories = _page(_pages(render_report(payload, generated_on=GENERATED_ON)), "Advisories")

    assert "Low reserves could lead to higher HOA fees and/or a special assessment." in advisories
    assert "funding plan" in advisories
    assert "Underfunded reserves" not in advisories


def test_saved_history_adds_a_bar_per_year_to_the_category_charts():
    payload = sample_like_payload()
    earlier = {
        2024: {"administrative": 100, "operating": 100, "visual": 100, "property": 91, "reserve": 41},
        2025: {"administrative": 100, "operating": 100, "visual": 100, "property": 88, "reserve": 47},
    }

    pages = _pages(render_report(payload, generated_on=GENERATED_ON, history=earlier))

    assert "The following graph illustrates this rating for 2024–2026:" in _page(pages, "Rating Specifics")
    property_page = _page(pages, "Property Category")
    assert "The following graph illustrates the rating for this category for 2024–2026:" in property_page
    assert "91% 2024 88% 2025 68% 2026" in property_page
