"""Bob's Rating Index rules as data (Rating Methodology - Patent.pdf).

Each choice where the doc is silent or contradicts itself is listed under
"Readings we chose from the doc" in docs/plans/2026-12-06-rating-index-plan.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Optional, Union

Category = Literal["administrative", "operating", "visual", "property", "reserve"]


@dataclass(frozen=True)
class CategoryInfo:
    id: Category
    label: str
    max: int


CATEGORIES = (
    CategoryInfo("administrative", "Administrative", 200),
    CategoryInfo("operating", "Operating", 250),
    CategoryInfo("visual", "Visual", 150),
    CategoryInfo("property", "Property", 100),
    CategoryInfo("reserve", "Reserve", 300),
)
CATEGORY_MAX = {c.id: c.max for c in CATEGORIES}

BANDS = ((900, "Excellent"), (800, "Very Good"), (600, "Good"), (450, "Fair"), (300, "Poor"), (0, "Below Poor"))


def band_for(total: int) -> str:
    return next(label for cutoff, label in BANDS if total >= cutoff)


@dataclass(frozen=True)
class Metric:
    id: str
    category: Category
    label: str
    question: str
    max_points: Decimal
    punitive: bool
    kind: Literal["yes_no", "lookup", "percent_funded", "progress"]
    answer_key: str  # two reserve-study metrics share one key
    full_when: Optional[bool]  # yes_no only: the answer that earns the points
    table: tuple[tuple[Decimal, Decimal], ...] = ()  # lookup only: (min, points), highest min first
    default: Union[bool, Decimal, None] = None


def _yes_no(id, category, label, question, max_points, punitive, full_when=True, answer_key=None) -> Metric:
    return Metric(
        id, category, label, question, Decimal(max_points), punitive, "yes_no",
        answer_key or id, full_when, default=full_when,
    )


def _lookup(id, category, label, question, max_points, punitive, table) -> Metric:
    rows = tuple((Decimal(floor), Decimal(points)) for floor, points in table)
    return Metric(
        id, category, label, question, Decimal(max_points), punitive, "lookup",
        id, None, rows, default=Decimal(100),
    )


_STUDY_QUESTION = "Is the reserve study up to date?"

METRICS = (
    _yes_no("adm_ccrs", "administrative", "CC&Rs", "Are the HOA's CC&Rs (Covenants, Codes & Regulations) on file and up to date?", 20, False),
    _yes_no("adm_bylaws", "administrative", "ByLaws", "Are the HOA's bylaws on file and up to date?", 20, False),
    _yes_no("adm_articles", "administrative", "Articles of Incorporation", "Are the Articles of Incorporation on file and up to date?", 20, False),
    _yes_no("adm_rules", "administrative", "Rules & Regulations", "Are the Rules & Regulations on file and up to date?", 20, False),
    _yes_no("adm_sos_statement", "administrative", "Statement of Information", "Is the Secretary of State Statement of Information officially stamped and current?", 20, False),
    _yes_no("adm_dre", "administrative", "DRE", "Is the DRE document officially stamped?", 20, False),
    _yes_no("adm_minutes", "administrative", "Minutes", "Does the HOA keep its minutes: annual minutes for fewer than 10 units, quarterly minutes for larger HOAs?", 20, False),
    _yes_no("adm_reserve_study", "administrative", "Reserve Study", _STUDY_QUESTION, 20, True, answer_key="reserve_study_current"),
    _yes_no("adm_pro_forma", "administrative", "Pro-Forma Budget", "Has the HOA prepared this year's pro-forma budget?", 20, True),
    _yes_no("adm_tax_returns", "administrative", "Tax Returns", "Were the HOA's annual tax returns filed on time?", 20, True),
    _yes_no("op_insurance", "operating", "Insurance", "Does the HOA have adequate insurance?", 15, True),
    _yes_no("op_budget_professional", "operating", "Operating Budget", "Was the operating budget prepared by a professional?", 15, True),
    _yes_no("op_reserve_money", "operating", "Reserve Money Allocated", "Is any money being allocated to the reserve?", 15, True),
    _yes_no("op_bills_on_time", "operating", "Operating Financial", "Does the HOA pay its bills on time?", 15, True),
    _yes_no("op_income_loss", "operating", "Income/Loss", "Does the HOA generate enough income to cover expenses?", 50, True),
    _yes_no("op_reserve_allocation", "operating", "Reserve Allocation", "Is the money allocated to the reserve enough to fund the reserves to at least 100%?", 50, True),
    _yes_no("op_cpa_review", "operating", "CPA Review", "Has a qualified CPA reviewed the financials?", 25, True),
    _yes_no("op_delinquency", "operating", "Delinquencies", "Do delinquencies exceed 3% of total fees collected?", 50, False, full_when=False),
    _yes_no("op_professional_mgmt", "operating", "Professional Management", "Is the HOA professionally managed?", 15, False),
    _lookup("vis_overall_look", "visual", "Overall Look", "How well do the buildings look, from 0 to 100%, considering landscaping, paint, siding, and roofing?", 45, True, ((75, 45), (50, 27), (0, 18))),
    _lookup("vis_walk_score", "visual", "Walking Score", "What is the HOA's walking score (0 to 100) on Trulia, Zillow, Realtor.com, or a similar site?", 45, False, ((80, 45), (60, "22.5"), (40, 15), (0, 10))),
    _lookup("vis_location", "visual", "Location", "How do unit values in the HOA's zip code compare with the city median, from 0 to 100%, averaged over the past five years?", 60, False, ((75, 60), (45, 45), (30, 30), (0, 10))),
    _yes_no("prop_insurance", "property", "Insurance", "Does the HOA have any insurance?", 10, True),
    _yes_no("prop_litigation", "property", "Litigation", "Is the HOA involved in any litigation?", 10, True, full_when=False),
    _yes_no("prop_foreclosures", "property", "Foreclosures", "Are there any foreclosures within the HOA?", 10, True, full_when=False),
    _yes_no("prop_code", "property", "Code Conformance", "Do all the buildings within the HOA conform to current code requirements?", 10, True),
    _yes_no("prop_owner_concentration", "property", "Ownership consolidation", "Does any single owner hold 10% or more of the units?", 10, True, full_when=False),
    _yes_no("prop_rentals", "property", "Rentals", "Are rentals within the HOA less than 20%?", 10, True),
    _yes_no("prop_economic", "property", "Economic index", "Have property values within the HOA been increasing?", 10, True),
    _yes_no("prop_master_assoc", "property", "Master Association", "Is the HOA part of a master association?", 10, False, full_when=False),
    _yes_no("prop_mixed_use", "property", "Mixed use", "Is this a mixed-use property?", 10, False, full_when=False),
    _yes_no("prop_leasehold", "property", "Fee Simple/Leasehold", "Is the property leasehold?", 10, False, full_when=False),
    Metric("res_funding", "reserve", "Reserve", "What percent funded is the reserve?", Decimal(140), True, "percent_funded", "res_funding", None),
    Metric("res_progress", "reserve", "Reserve Progress", "What was the reserve's percent funded last year?", Decimal(14), False, "progress", "last_year_percent_funded", None),
    _yes_no("res_study", "reserve", "Reserve Study", _STUDY_QUESTION, 50, True, answer_key="reserve_study_current"),
    _yes_no("res_actual_v_plan", "reserve", "Actual v Plan", "Has the HOA been following the budgeting plan?", 50, True),
    _yes_no("res_special_assessment", "reserve", "Special Assessment", "Is there a current special assessment?", 60, True, full_when=False),
)
