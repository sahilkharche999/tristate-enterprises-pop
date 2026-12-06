"""Every expected value here comes from Bob's Rating Methodology - Patent.pdf
("the doc") or Sample report.pdf ("the sample"), not from the engine."""

from decimal import Decimal as D

import pytest

from app.rating_index.engine import PlanYear, project, score_year
from app.rating_index.metrics import band_for

FULLY_FUNDED = {"res_funding": D(100)}


def _lost(result):
    return {c: s.punitive_lost for c, s in result.categories.items()}


def test_healthy_fully_funded_hoa_scores_1000_excellent():
    result = score_year(2026, FULLY_FUNDED, [])

    assert result.total == 1000
    assert result.band == "Excellent"
    assert {c: (s.score, s.percent) for c, s in result.categories.items()} == {
        "administrative": (200, 100),
        "operating": (250, 100),
        "visual": (150, 100),
        "property": (100, 100),
        "reserve": (300, 100),
    }


def test_litigation_from_year_three_follows_the_sample_property_trend():
    # Sample page 9: 100%, 100%, then litigation from 2021 gives 86%, 79%, 73%.
    # The doc's Step 6 keeps adding the 10-point loss for five years, so 69, then 68 for good.
    history, percents = [], []
    for year in range(2019, 2027):
        result = score_year(year, {**FULLY_FUNDED, "prop_litigation": year >= 2021}, history)
        percents.append(result.categories["property"].percent)
        history.insert(0, _lost(result))

    assert percents == [100, 100, 86, 79, 73, 69, 68, 68]


# Sample page 6, 2023 to 2032: start reserves, component liability, expenses, interest, allocation.
SAMPLE_PLAN = [
    PlanYear(2023 + i, D(start), D(liability), D(55000), D(interest), D(allocation))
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


def test_sample_projection_settles_at_968():
    # Litigation since 2021, so 2021 and 2022 each lost 10 Property points. 46 units.
    rows = project({"prop_litigation": True}, SAMPLE_PLAN, 46, [{"property": D(10)}, {"property": D(10)}])

    assert rows[0].percent_funded == 78
    assert rows[0].surplus == -110000
    assert [r.surplus_per_unit for r in rows] == [
        -2391, -1665, -392, 1057, 2693, 4524, 6560, 8813, 11294, 14015,
    ]
    # 968 = 200 + 250 + 150 + 300 + Property's floor of 68 once five litigation years stack.
    # The sample's earlier scores (866 to 965, and 968 already in 2029) use Bob's percent-funded
    # table, which the doc does not give. With the linear placeholder, 2025's 97% funded still
    # costs a fifth of 4.2 points in 2029, so the plateau starts in 2030.
    scores = [r.score for r in rows]
    assert scores[-3:] == [968, 968, 968]
    assert max(scores) == 968


def test_doc_worked_example_gives_10_not_the_printed_13():
    # Doc pages 7-8, Operating: Mc 250, items sum to 100, this year's punitive loss 100, last year's 225.
    # Step 2: Dsc = 150. Step 3: Hr = 250 - 150/2 = 175. Steps 4-5: Hf = 0.7, Ir = 122.5.
    # Steps 6-7: Cr = 250 - 225*4/5 - 100/2 = 20, Cf = 0.08. Step 8: round(122.5 * 0.08) = round(9.8) = 10.
    # The doc prints 13 because its Step 3 subtracts half of sc (100) instead of half of Dsc,
    # skipping Step 2: Hr = 200, Ir = 160, round(160 * 0.08) = round(12.8) = 13.
    answers = {
        **FULLY_FUNDED,
        "op_income_loss": False,  # punitive, 50
        "op_reserve_allocation": False,  # punitive, 50
        "op_delinquency": True,  # not punitive, 50
    }
    operating = score_year(2026, answers, [{"operating": D(225)}]).categories["operating"]

    assert operating.points == 100
    assert operating.punitive_lost == 100
    assert operating.score == 10


def test_lookup_tables_read_by_min_column():
    answers = {**FULLY_FUNDED, "vis_walk_score": D(55), "vis_overall_look": D("74.99"), "vis_location": D(30)}
    points = score_year(2026, answers, []).metric_points

    assert points["vis_walk_score"] == 15  # 55 sits in the doc's 50-59 gap, so the 40 row
    assert points["vis_overall_look"] == 27
    assert points["vis_location"] == 30
    assert score_year(2026, {"vis_walk_score": D(80)}, []).metric_points["vis_walk_score"] == 45


@pytest.mark.parametrize(
    "total, band",
    [(900, "Excellent"), (899, "Very Good"), (600, "Good"), (599, "Fair"), (449, "Poor"), (299, "Below Poor")],
)
def test_band_cutoffs(total, band):
    assert band_for(total) == band


def test_reserve_funding_progress_and_cap():
    result = score_year(2026, {"res_funding": D(78), "last_year_percent_funded": D(70)}, [])
    assert result.metric_points["res_funding"] == D("109.2")  # 140 x 78%
    assert result.metric_points["res_progress"] == 14
    assert result.categories["reserve"].points == D("283.2")  # 109.2 + 14 + 50 + 50 + 60

    flat = score_year(2026, {"res_funding": D(78), "last_year_percent_funded": D(78)}, [])
    assert flat.metric_points["res_progress"] == 0

    full = score_year(2026, {"res_funding": D(100), "last_year_percent_funded": D(90)}, [])
    assert full.categories["reserve"].points == 300  # 314 before the cap
    assert full.categories["reserve"].score == 300


def test_category_at_exactly_half_rounds_up():
    # Administrative missing one non-punitive item: sc = 180, Dsc = 20, Hr = 190, Hf = 0.95,
    # Ir = 180.5, Cr = 200, Cf = 1, so the raw score is exactly 180.5. Python's round() gives 180.
    result = score_year(2026, {**FULLY_FUNDED, "adm_bylaws": False}, [])

    assert result.categories["administrative"].score == 181
    assert result.total == 981


def test_first_projected_year_uses_the_rating_years_percent_funded():
    # The package prints a whole percent, or the manager overrides it. The rating year's
    # projected score must then equal the rating year's own score.
    answers = {"res_funding": D(46)}
    plan = [PlanYear(2026, D(2260000), D(4755632), D(0), D(0), D(0))]

    first = project(answers, plan, 279, [])[0]

    assert first.percent_funded == 46
    assert first.score == score_year(2026, answers, []).total


def test_negative_reserves_score_like_zero_percent_funded():
    # A projected year can start with a negative reserve balance. The doc's formula
    # is 140 x percent funded, so the points stop at 0 the same way they stop at 140.
    broke = score_year(2026, {"res_funding": D(-90)}, [])
    empty = score_year(2026, {"res_funding": D(0)}, [])

    assert broke.metric_points["res_funding"] == 0
    assert broke.categories["reserve"].punitive_lost == 140
    assert broke.total == empty.total
