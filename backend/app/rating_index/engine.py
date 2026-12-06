"""Pure Rating Index scoring: answers in, scores out."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping, Sequence, Union

from .metrics import CATEGORIES, METRICS, Category, Metric, band_for

Answers = Mapping[str, Union[bool, Decimal]]
History = Sequence[Mapping[Category, Decimal]]  # punitive points lost, last year first, up to 4 years

# Step 6 weights for this year's punitive loss, then last year's, back to four years ago.
PENALTY_WEIGHTS = (Decimal("0.5"), Decimal("0.8"), Decimal("0.6"), Decimal("0.4"), Decimal("0.2"))

_FUNDED_KEY = next(m.answer_key for m in METRICS if m.kind == "percent_funded")
_LAST_YEAR_KEY = next(m.answer_key for m in METRICS if m.kind == "progress")


@dataclass(frozen=True)
class CategoryScore:
    category: Category
    score: int
    max: int
    points: Decimal  # Step 1 sum, capped at max
    punitive_lost: Decimal  # stored, then read as history by later years

    @property
    def percent(self) -> int:
        return _round_half_up(Decimal(self.score) / self.max * 100)


@dataclass(frozen=True)
class YearScore:
    year: int
    total: int
    band: str
    categories: dict[Category, CategoryScore]
    metric_points: dict[str, Decimal]


@dataclass(frozen=True)
class PlanYear:
    year: int
    start_reserves: Decimal
    component_liability: Decimal
    expenses: Decimal
    interest: Decimal
    allocation: Decimal


@dataclass(frozen=True)
class ProjectionYear:
    plan: PlanYear
    percent_funded: Decimal
    surplus: Decimal
    surplus_per_unit: Decimal
    score: int


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _points(metric: Metric, values: Mapping[str, object]) -> Decimal:
    value = values[metric.answer_key]
    if metric.kind == "yes_no":
        return metric.max_points if value == metric.full_when else Decimal(0)
    if metric.kind == "lookup":
        return next((points for floor, points in metric.table if value >= floor), Decimal(0))
    if metric.kind == "percent_funded":
        return Decimal(0) if value is None else metric.max_points * min(max(value, Decimal(0)), Decimal(100)) / 100
    funded = values[_FUNDED_KEY]
    improved = value is not None and funded is not None and funded > value
    return metric.max_points if improved else Decimal(0)


def score_year(year: int, answers: Answers, history: History) -> YearScore:
    values = {
        m.answer_key: m.default if answers.get(m.answer_key) is None else answers[m.answer_key]
        for m in METRICS
    }
    metric_points = {m.id: _points(m, values) for m in METRICS}
    categories = {}
    for info in CATEGORIES:
        metrics = [m for m in METRICS if m.category == info.id]
        mc = Decimal(info.max)
        points = min(sum(metric_points[m.id] for m in metrics), mc)
        lost = sum(m.max_points - metric_points[m.id] for m in metrics if m.punitive)
        penalties = [lost, *(earlier.get(info.id, 0) for earlier in history)]
        compliance = max(Decimal(0), mc - sum(w * p for w, p in zip(PENALTY_WEIGHTS, penalties)))
        interim = mc * ((1 + points / mc) / 2) ** 2
        categories[info.id] = CategoryScore(info.id, _round_half_up(interim * compliance / mc), info.max, points, lost)
    total = sum(c.score for c in categories.values())
    return YearScore(year, total, band_for(total), categories, metric_points)


def project(answers: Answers, plan: Sequence[PlanYear], units: int, history: History) -> list[ProjectionYear]:
    rolling = list(history)
    last_year = answers.get(_LAST_YEAR_KEY)
    rows = []
    for index, row in enumerate(plan):
        funded = row.start_reserves / row.component_liability * 100 if row.component_liability else Decimal(0)
        if index == 0 and answers.get(_FUNDED_KEY) is not None:
            # The first row is the rating year, so it must agree with score_year on the same answers.
            funded = answers[_FUNDED_KEY]
        scored = score_year(row.year, {**answers, _FUNDED_KEY: funded, _LAST_YEAR_KEY: last_year}, rolling)
        rolling.insert(0, {c: s.punitive_lost for c, s in scored.categories.items()})
        surplus = row.start_reserves - row.component_liability
        per_unit = Decimal(_round_half_up(surplus / units)) if units else Decimal(0)
        rows.append(ProjectionYear(row, funded, surplus, per_unit, scored.total))
        last_year = funded
    return rows
