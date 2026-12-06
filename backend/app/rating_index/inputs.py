"""Rating Index answers the tool can fill in from data it already holds.

Two tiers, like `chip_preview_values`. When the disclosure package's inputs
resolve, the budget figures come from one `_compute_all` call. When they do
not, settings, documents, and the assessment setup still answer, and the
budget rows are left to the manager.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal
from typing import Any, Optional, Union

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai_implementation.db.models import HOASettings, Property
from ..disclosure_package.compiler import CompileError, _compute_all
from ..disclosure_package.preflight import _parse_reserve_study_date
from ..disclosure_package.service import _resolve_preflight_inputs
from .engine import PlanYear, project

logger = logging.getLogger(__name__)

PROJECTION_YEARS = 10

Prefill = dict[str, tuple[Union[bool, Decimal], str]]  # answer key -> (value, note)


def load_budget(session: Session, hoa_id: int, year: int) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    """The disclosure package's computed figures, or None and the reason they are unavailable."""
    try:
        b = _resolve_preflight_inputs(session, hoa_id, year)
        out = _compute_all(b.spec, b.budget_draft, b.reserve_snapshot, b.hoa_metadata, effective_hoa_settings=b.overrides)
        return out["computed"], None
    except (CompileError, LookupError) as exc:
        return None, str(exc)
    except Exception as exc:  # the rating screen must open even when the package cannot compute
        logger.exception("Rating Index: budget figures failed for HOA %s", hoa_id)
        return None, f"Could not compute this HOA's budget figures: {exc}"


def plan_years(computed: dict[str, Any]) -> list[PlanYear]:
    """The first ten funding-plan rows.

    A row's liability is the previous row's end-of-year figure. The first row
    uses the headline liability, so it matches the package's percent funded.
    """
    rows = (computed.get("thirty_year_funding_plan") or [])[:PROJECTION_YEARS]
    liabilities = [computed["total_estimated_liability"], *(r["estimated_liability"] for r in rows)]
    return [
        PlanYear(
            year=int(r["year"]),
            start_reserves=_dec(r["beginning_balance"]),
            component_liability=_dec(liability),
            expenses=_dec(r["annual_expenditure"]),
            interest=_dec(r["interest"]),
            allocation=_dec(r["annual_contribution"]),
        )
        for r, liability in zip(rows, liabilities)
    ]


def budget_answers(
    session: Session,
    prop: Property,
    year: int,
    computed: Optional[dict[str, Any]],
    plan: list[PlanYear],
    last_year_funded: Optional[Decimal],
) -> Prefill:
    """Each answer the data settles, yes or no. Missing data leaves the row out."""
    found: Prefill = {"adm_ccrs": (True, "Given to every HOA")}
    settings = session.query(HOASettings).filter_by(property_id=prop.id).one_or_none()

    if _exists(session, "SELECT 1 FROM dre_documents WHERE property_id = :hoa AND status = 'active' "
                        "AND document_type = 'dre' AND file_id NOT LIKE 'manual/%'", prop.id):
        found["adm_dre"] = (True, "DRE document on file")

    study_raw = (settings.reserve_study_date or "").strip() if settings else ""
    study_date = _parse_reserve_study_date(study_raw)
    if study_date:
        found["reserve_study_current"] = (study_date >= date(year - 2, 1, 1), f"Reserve study dated {study_raw}")

    if computed is not None or _exists(session, "SELECT 1 FROM budget_versions WHERE property_id = :hoa", prop.id):
        found["adm_pro_forma"] = (True, "Budget on file")

    manager = (settings.management_company or "").strip() if settings else ""
    if manager:
        found["op_budget_professional"] = found["op_professional_mgmt"] = (True, f"Managed by {manager}")

    cpa = (settings.cpa_firm_name or "").strip() if settings else ""
    if cpa:
        found["op_cpa_review"] = (True, f"Reviewed by {cpa}")

    categorized, mixed = session.execute(
        text(
            "SELECT COUNT(category), SUM(category IN ('commercial', 'mixed')) FROM assessment_units "
            "WHERE assessment_setup_id = (SELECT id FROM assessment_setups WHERE property_id = :hoa "
            "AND status = 'approved' ORDER BY id DESC LIMIT 1)"
        ),
        {"hoa": prop.id},
    ).one()
    if categorized:
        found["prop_mixed_use"] = (bool(mixed), f"From assessment setup: {mixed or 0} of {categorized} units commercial or mixed")

    if last_year_funded is not None:
        found["last_year_percent_funded"] = (last_year_funded, f"From your {year - 1} rating: {last_year_funded}% funded")

    if computed is None:
        return found

    funded = _dec(computed["percent_funded"])
    found["res_funding"] = (funded, f"From budget: {funded}% funded")

    monthly = _dec(computed["monthly_replacement_contribution_total"])
    found["op_reserve_money"] = (monthly > 0, f"From budget: ${monthly:,.0f} a month to reserves")

    excess = _dec(computed["excess_revenues_over_expenses_operations"])
    found["op_income_loss"] = (
        excess >= 0,
        f"From budget: operating {'surplus' if excess >= 0 else 'deficit'} of ${abs(excess):,.0f}",
    )

    special = any(
        entry.get("status") == "approved_scheduled" and _assessment_year(entry) == year
        for entry in computed.get("special_assessments") or []
    )
    found["res_special_assessment"] = (special, f"From budget: {'a' if special else 'no'} special assessment in {year}")

    if plan:
        reached = next((p.plan.year for p in project({"res_funding": funded}, plan, 0, []) if p.percent_funded >= 100), None)
        found["op_reserve_allocation"] = (
            reached is not None,
            f"From budget: reaches 100% funded in {reached}" if reached else f"From budget: under 100% funded through {plan[-1].year}",
        )
    return found


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def _exists(session: Session, sql: str, hoa_id: int) -> bool:
    return session.execute(text(sql + " LIMIT 1"), {"hoa": hoa_id}).first() is not None


def _assessment_year(entry: dict[str, Any]) -> Optional[int]:
    """A forecast entry's `year`, else the year in its due date (MM/DD/YYYY or YYYY-MM-DD)."""
    match = re.search(r"\b(\d{4})\b", str(entry.get("year") or entry.get("due_date") or ""))
    return int(match.group(1)) if match else None
