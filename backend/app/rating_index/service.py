"""Rating Index storage and the JSON the screen and the PDF read.

`load_rating` returns the GET body of the API contract in
docs/plans/2026-12-06-rating-index-plan.md as a plain JSON-ready dict.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Optional, Union

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai_implementation.db.models import Property
from ..disclosure_package.service import _latest_fiscal_year
from . import inputs
from .engine import ProjectionYear, YearScore, project, score_year
from .metrics import CATEGORIES, METRICS

# One entry per answer key, in the doc's order. Both reserve-study metrics share a key and a default.
_DEFAULTS = {m.answer_key: m.default for m in METRICS}
_KINDS = {m.answer_key: m.kind for m in METRICS}
_OPTIONAL = {m.answer_key for m in METRICS if m.kind == "progress"}  # a bonus, so an empty answer costs nothing
_HISTORY_YEARS = 4

_UPSERT = text(
    """
    INSERT INTO rating_index_years (property_id, rating_year, answers_json, result_json)
    VALUES (:hoa, :year, :answers, :result)
    ON CONFLICT (property_id, rating_year) DO UPDATE SET
        answers_json = excluded.answers_json,
        result_json = excluded.result_json,
        version_int = rating_index_years.version_int + 1,
        updated_at = datetime('now')
    WHERE rating_index_years.version_int = :version
    """
)


class StaleRating(Exception):
    """The saved rating changed since the client read it."""


def load_rating(session: Session, hoa_id: int, year: Optional[int] = None) -> dict:
    """The GET body for one HOA and year, scored from the saved answers."""
    prop, year, saved = _open(session, hoa_id, year)
    current = saved.get(year, {})
    evaluated, _, _ = _evaluate(session, prop, year, _parse_answers(current.get("answers", {})), saved)
    return _body(prop, year, current.get("version", 0), evaluated, current.get("report", {}))


def earlier_percents(session: Session, hoa_id: int, year: int) -> dict[int, dict[str, int]]:
    """Category percents of the up to four earlier saved years, for the PDF's charts."""
    _, _, saved = _open(session, hoa_id, year)
    return {
        earlier: {category: c["percent"] for category, c in row["result"]["categories"].items()}
        for earlier, row in saved.items()
        if earlier < year and row["result"]
    }


def preview_rating(session: Session, hoa_id: int, year: Optional[int], answers: Any) -> dict:
    """Score unsaved answers. Saves nothing."""
    prop, year, saved = _open(session, hoa_id, year)
    evaluated, _, _ = _evaluate(session, prop, year, _parse_answers(answers), saved)
    return _jsonable({key: evaluated[key] for key in ("answers", "unconfirmed", "result", "projection")})


def save_rating(session: Session, hoa_id: int, year: Optional[int], if_match: int, body: Any) -> dict:
    """Replace the manager's answers for the year and store its score. Raises StaleRating on a version mismatch."""
    if not isinstance(body, dict):
        raise ValueError("The body must be a JSON object.")
    manager = _parse_answers(body.get("answers", {}))
    report_in = _parse_report(body.get("report", {}))
    prop, year, saved = _open(session, hoa_id, year)
    current = saved.get(year, {})
    version = current.get("version", 0)
    if if_match != version:
        raise StaleRating
    report = {**current.get("report", {}), **report_in}
    evaluated, score, values = _evaluate(session, prop, year, manager, saved)

    stored_result = _result(score)
    for category, scored in score.categories.items():
        stored_result["categories"][category]["punitive_lost"] = scored.punitive_lost
    stored_result["percent_funded"] = values["res_funding"]
    written = session.execute(_UPSERT, {
        "hoa": prop.id,
        "year": year,
        "answers": json.dumps(_jsonable({"answers": manager, "report": report})),
        "result": json.dumps(_jsonable(stored_result)),
        "version": version,
    }).rowcount
    if not written:  # another save landed between the read and this write
        session.rollback()
        raise StaleRating
    session.commit()
    return _body(prop, year, version + 1, evaluated, report)


def _open(session: Session, hoa_id: int, year: Optional[int]) -> tuple[Property, int, dict[int, dict]]:
    prop = session.get(Property, hoa_id)
    if prop is None:
        raise LookupError(f"HOA not found: {hoa_id}")
    year = year or _latest_fiscal_year(session, hoa_id)
    rows = session.execute(
        text(
            "SELECT rating_year, answers_json, result_json, version_int FROM rating_index_years "
            "WHERE property_id = :hoa AND rating_year BETWEEN :first AND :year"
        ),
        {"hoa": hoa_id, "first": year - _HISTORY_YEARS, "year": year},
    )
    saved = {
        row.rating_year: {
            **json.loads(row.answers_json),
            "result": json.loads(row.result_json) if row.result_json else None,
            "version": row.version_int,
        }
        for row in rows
    }
    return prop, year, saved


def _evaluate(
    session: Session, prop: Property, year: int, manager: dict[str, Any], saved: dict[int, dict]
) -> tuple[dict[str, Any], YearScore, dict[str, Any]]:
    computed, reason = inputs.load_budget(session, prop.id, year)
    plan = inputs.plan_years(computed) if computed is not None else []
    last_year = ((saved.get(year - 1) or {}).get("result") or {}).get("percent_funded")
    budget = inputs.budget_answers(
        session, prop, year, computed, plan, None if last_year is None else Decimal(last_year)
    )

    answers = {}
    for key, default in _DEFAULTS.items():
        if key in manager:
            answers[key] = {"value": manager[key], "source": "manager", "note": None}
        elif key in budget:
            answers[key] = {"value": budget[key][0], "source": "budget", "note": budget[key][1]}
        else:
            answers[key] = {"value": default, "source": "default", "note": None}
    values = {key: answer["value"] for key, answer in answers.items()}

    # Punitive points lost in each of the four earlier years, last year first. A year never saved lost nothing.
    history = []
    for earlier in range(year - 1, year - 1 - _HISTORY_YEARS, -1):
        result = (saved.get(earlier) or {}).get("result") or {"categories": {}}
        history.append({category: Decimal(c["punitive_lost"]) for category, c in result["categories"].items()})
    score = score_year(year, values, history)
    evaluated = {
        "answers": answers,
        "unconfirmed": [key for key, answer in answers.items() if answer["source"] == "default" and key not in _OPTIONAL],
        "budget_data": {"available": computed is not None, "reason": reason},
        "result": _result(score),
        "projection": [_projection_row(p) for p in project(values, plan, prop.units or 0, history)],
    }
    return evaluated, score, values


def _body(prop: Property, year: int, version: int, evaluated: dict[str, Any], report: dict[str, str]) -> dict:
    return _jsonable({
        "hoa": {"id": prop.id, "name": prop.name, "city": prop.city, "units": prop.units},
        "year": year,
        "version_int": version,
        "categories": [asdict(c) for c in CATEGORIES],
        "metrics": [_sized(asdict(m), prop.units) for m in METRICS],
        **evaluated,
        "report": {"prepared_for": "", "overview": _overview(prop), **report},
    })


def _sized(metric: dict[str, Any], units: Optional[int]) -> dict[str, Any]:
    """Minutes are due annually under 10 units and quarterly from 10 up. Unknown units keep the question that names both."""
    if metric["id"] == "adm_minutes" and units:
        metric["question"] = f"Does the HOA keep its {'annual' if units < 10 else 'quarterly'} minutes?"
    return metric


def _result(score: YearScore) -> dict[str, Any]:
    return {
        "year": score.year,
        "total": score.total,
        "band": score.band,
        "categories": {
            category: {"score": c.score, "max": c.max, "percent": c.percent}
            for category, c in score.categories.items()
        },
        "metric_points": score.metric_points,
    }


def _projection_row(p: ProjectionYear) -> dict[str, Any]:
    return {
        **asdict(p.plan),
        "percent_funded": p.percent_funded.quantize(Decimal("0.1"), ROUND_HALF_UP),
        "surplus": p.surplus,
        "surplus_per_unit": p.surplus_per_unit,
        "score": p.score,
    }


def _overview(prop: Property) -> str:
    size = f"{_article(prop.units)} {prop.units}-unit" if prop.units else "a"
    place = ", ".join(part for part in (prop.city, prop.state) if part)
    return f"{prop.name} is {size} homeowners association" + (f" in {place}." if place else ".")


def _article(number: int) -> str:
    digits = str(number)
    spoken_first = digits[: len(digits) % 3 or 3]  # the group read before "thousand": 8, 11, 18, 80...
    return "an" if spoken_first.startswith("8") or spoken_first in ("11", "18") else "a"


def _parse_answers(raw: Any) -> dict[str, Union[bool, Decimal]]:
    """Manager answers from a request or a saved row. `null` means no answer."""
    if not isinstance(raw, dict):
        raise ValueError("answers must be a JSON object.")
    parsed: dict[str, Union[bool, Decimal]] = {}
    for key, value in raw.items():
        if key not in _KINDS:
            raise ValueError(f"Unknown answer: {key}")
        if value is None:
            continue
        if _KINDS[key] == "yes_no":
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false.")
            parsed[key] = value
            continue
        try:
            number = None if isinstance(value, bool) else Decimal(str(value))
        except InvalidOperation:
            number = None
        limit = 100 if _KINDS[key] == "lookup" else 1_000_000  # percent funded can pass 100
        if number is None or not number.is_finite() or not 0 <= number <= limit:
            raise ValueError(f"{key} must be a number from 0 to {limit:,}.")
        parsed[key] = number
    return parsed


def _parse_report(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("report must be a JSON object.")
    report = {key: raw[key] for key in ("prepared_for", "overview") if key in raw}
    if any(not isinstance(value, str) for value in report.values()):
        raise ValueError("prepared_for and overview must be text.")
    return report


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _jsonable(v) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value
