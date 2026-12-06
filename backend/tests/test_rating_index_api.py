"""API tests for /hoa/{hoa_id}/rating-index (docs/plans/2026-12-06-rating-index-plan.md, PR 2).

Expected scores come from Bob's sample report: Property reads 100, 86, 79 as
litigation runs for one and then two years.
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import text

from app.ai_implementation.db.models import HOASettings, Property
from app.rating_index import inputs


def _hoa(db_session, name, **fields):
    prop = Property(name=name, hoa_code=name[:6], **{"units": 46, **fields})
    db_session.add(prop)
    db_session.commit()
    return prop


def _put(client, hoa_id, year, answers, version, report=None):
    body = {"answers": answers, **({"report": report} if report is not None else {})}
    return client.put(f"/hoa/{hoa_id}/rating-index?year={year}", json=body, headers={"If-Match": str(version)})


def _fake_budget(percent_funded=46):
    """`_compute_all`'s computed figures for an HOA whose reserve gains $100,000 a year.

    `estimated_liability` is end of year, so the 2027 row starts on 2026's $1,000,000.
    """
    plan = [
        {
            "year": 2026 + i, "beginning_balance": 460_000 + 100_000 * i, "annual_contribution": 144_000,
            "annual_expenditure": 50_000, "interest": 4_000, "ending_balance": 560_000 + 100_000 * i,
            "estimated_liability": 1_000_000 + 10_000 * i, "percent_funded": 0,
        }
        for i in range(30)
    ]
    return {
        "percent_funded": percent_funded,
        "total_estimated_liability": Decimal("1000000"),
        "thirty_year_funding_plan": plan,
        "excess_revenues_over_expenses_operations": Decimal("-500"),
        "total_expenses_operations": Decimal("200000"),
        "monthly_replacement_contribution_total": Decimal("12000"),
        "special_assessments": [{"status": "approved_scheduled", "due_date": "03/01/2026", "amount_per_unit": 500}],
    }


def test_get_matches_the_contract_shape(client, db_session):
    prop = _hoa(db_session, "Elm Rating HOA", units=8, city="Mountain View", state="CA", portfolio_year=2027)

    r = client.get(f"/hoa/{prop.id}/rating-index")
    assert r.status_code == 200, r.text
    body = r.json()
    assert list(body) == [
        "hoa", "year", "version_int", "categories", "metrics", "answers",
        "unconfirmed", "budget_data", "result", "projection", "report",
    ]
    assert body["hoa"] == {"id": prop.id, "name": "Elm Rating HOA", "city": "Mountain View", "units": 8}
    assert body["year"] == 2027
    assert body["version_int"] == 0
    assert [c["id"] for c in body["categories"]] == ["administrative", "operating", "visual", "property", "reserve"]
    assert len(body["metrics"]) == 37
    litigation = next(m for m in body["metrics"] if m["id"] == "prop_litigation")
    assert litigation == {
        "id": "prop_litigation", "category": "property", "label": "Litigation",
        "question": "Is the HOA involved in any litigation?", "max_points": "10", "punitive": True,
        "kind": "yes_no", "answer_key": "prop_litigation", "full_when": False, "table": [], "default": False,
    }
    walk = next(m for m in body["metrics"] if m["id"] == "vis_walk_score")
    assert walk["table"][1] == ["60", "22.5"] and walk["default"] == "100"
    assert len(body["answers"]) == 36  # the two reserve-study metrics share one answer
    assert body["answers"]["prop_litigation"] == {"value": False, "source": "default", "note": None}
    assert body["answers"]["adm_ccrs"] == {"value": True, "source": "budget", "note": "Given to every HOA"}
    assert "prop_litigation" in body["unconfirmed"] and "adm_ccrs" not in body["unconfirmed"]
    assert body["result"]["categories"]["property"] == {"score": 100, "max": 100, "percent": 100}
    assert body["report"] == {
        "prepared_for": "",
        "overview": "Elm Rating HOA is an 8-unit homeowners association in Mountain View, CA.",
    }


def test_hoa_without_a_draft_still_opens(client, db_session):
    prop = _hoa(db_session, "No Draft Rating HOA")

    r = client.get(f"/hoa/{prop.id}/rating-index?year=2026")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["budget_data"] == {"available": False, "reason": "Active draft not found"}
    assert body["projection"] == []
    assert body["answers"]["res_funding"] == {"value": None, "source": "default", "note": None}
    assert body["answers"]["op_income_loss"]["source"] == "default"
    assert "res_funding" in body["unconfirmed"]


def test_res_funding_is_the_package_percent_funded(client, db_session, monkeypatch):
    prop = _hoa(db_session, "Budget Rating HOA")
    monkeypatch.setattr(inputs, "load_budget", lambda session, hoa_id, year: (_fake_budget(46), None))

    body = client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()
    answers = body["answers"]
    assert body["budget_data"] == {"available": True, "reason": None}
    assert answers["res_funding"] == {"value": "46", "source": "budget", "note": "From budget: 46% funded"}
    assert answers["op_reserve_money"]["value"] is True
    assert answers["op_income_loss"]["value"] is False  # a $500 operating deficit
    assert answers["op_reserve_allocation"] == {
        "value": True, "source": "budget", "note": "From budget: reaches 100% funded in 2032",
    }
    assert answers["res_special_assessment"]["value"] is True  # due 03/01/2026
    assert answers["adm_pro_forma"]["value"] is True

    projection = body["projection"]
    assert len(projection) == 10
    assert projection[0] == {
        "year": 2026, "start_reserves": "460000", "component_liability": "1000000", "expenses": "50000",
        "interest": "4000", "allocation": "144000", "percent_funded": "46.0", "surplus": "-540000",
        "surplus_per_unit": "-11739", "score": body["result"]["total"],
    }
    assert projection[1]["percent_funded"] == "56.0"


def test_settings_documents_and_setup_prefill_answers(client, db_session):
    prop = _hoa(db_session, "Prefill Rating HOA")
    db_session.add(HOASettings(
        property_id=prop.id, management_company="Acme Management",
        cpa_firm_name="Smith CPA", reserve_study_date="November 25, 2024",
    ))
    db_session.execute(text(
        "INSERT INTO dre_documents (property_id, file_id, file_name, document_type) VALUES (:p, 'dre/a.pdf', 'a.pdf', 'dre')"
    ), {"p": prop.id})
    setup_id = db_session.execute(text(
        "INSERT INTO assessment_setups (property_id, setup_type, display_mode, status) VALUES (:p, 'per_unit', 'per_unit', 'approved')"
    ), {"p": prop.id}).lastrowid
    db_session.execute(text(
        "INSERT INTO assessment_units (assessment_setup_id, unit_number, category) VALUES (:s, '1', 'residential'), (:s, '2', 'commercial')"
    ), {"s": setup_id})
    db_session.commit()

    answers = client.get(f"/hoa/{prop.id}/rating-index?year=2027").json()["answers"]
    assert answers["adm_dre"]["value"] is True
    assert answers["op_budget_professional"]["value"] is True
    assert answers["op_professional_mgmt"]["note"] == "Managed by Acme Management"
    assert answers["op_cpa_review"]["value"] is True
    assert answers["prop_mixed_use"]["value"] is True
    # A study from Nov 2024 is older than 24 months before Jan 1, 2027, but current for 2026.
    assert answers["reserve_study_current"] == {
        "value": False, "source": "budget", "note": "Reserve study dated November 25, 2024",
    }
    answers_2026 = client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["answers"]
    assert answers_2026["reserve_study_current"]["value"] is True
    assert answers["adm_pro_forma"]["source"] == "default"  # no budget yet


def test_litigation_in_the_first_saved_year_costs_14_points(client, db_session):
    prop = _hoa(db_session, "Litigation Rating HOA")
    before = client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["result"]

    r = _put(client, prop.id, 2026, {"prop_litigation": True}, version=0)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["version_int"] == 1
    assert body["answers"]["prop_litigation"] == {"value": True, "source": "manager", "note": None}
    assert before["categories"]["property"]["score"] == 100
    assert body["result"]["categories"]["property"] == {"score": 86, "max": 100, "percent": 86}
    assert body["result"]["total"] == before["total"] - 14


def test_saved_years_carry_the_penalty_forward(client, db_session):
    prop = _hoa(db_session, "History Rating HOA")
    assert _put(client, prop.id, 2027, {"prop_litigation": True}, version=0).status_code == 200

    r = _put(client, prop.id, 2028, {"prop_litigation": True}, version=0)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["categories"]["property"]["score"] == 79
    assert client.get(f"/hoa/{prop.id}/rating-index?year=2028").json()["result"]["categories"]["property"]["score"] == 79


def test_last_years_saved_percent_funded_fills_reserve_progress(client, db_session):
    prop = _hoa(db_session, "Progress Rating HOA")
    assert _put(client, prop.id, 2026, {"res_funding": "46"}, version=0).status_code == 200

    answers = client.get(f"/hoa/{prop.id}/rating-index?year=2027").json()["answers"]
    assert answers["last_year_percent_funded"] == {
        "value": "46", "source": "budget", "note": "From your 2026 rating: 46% funded",
    }


def test_put_replaces_answers_and_keeps_the_report(client, db_session):
    prop = _hoa(db_session, "Report Rating HOA")
    report = {"prepared_for": "Board of Directors", "overview": "A quiet HOA."}
    assert _put(client, prop.id, 2026, {"prop_litigation": True}, version=0, report=report).status_code == 200

    r = _put(client, prop.id, 2026, {"prop_litigation": None}, version=1)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["version_int"] == 2
    assert body["answers"]["prop_litigation"]["source"] == "default"
    assert body["report"] == report
    assert client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["report"] == report


def test_stale_if_match_returns_412(client, db_session):
    prop = _hoa(db_session, "Stale Rating HOA")
    assert _put(client, prop.id, 2026, {}, version=0).status_code == 200

    assert _put(client, prop.id, 2026, {"prop_litigation": True}, version=0).status_code == 412
    assert client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["answers"]["prop_litigation"]["source"] == "default"


def test_score_preview_saves_nothing(client, db_session):
    prop = _hoa(db_session, "Preview Rating HOA")

    r = client.post(f"/hoa/{prop.id}/rating-index/score?year=2026", json={"answers": {"prop_litigation": True}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert list(body) == ["answers", "unconfirmed", "result", "projection"]
    assert body["result"]["categories"]["property"]["score"] == 86
    assert client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["version_int"] == 0


@pytest.mark.parametrize("answers", [
    {"not_a_metric": True}, {"prop_litigation": "yes"}, {"vis_walk_score": "lots"},
    {"res_funding": "NaN"}, {"res_funding": "1e9999999"}, {"res_funding": "1000001"},
    {"vis_overall_look": "101"}, {"vis_walk_score": "100.5"}, {"vis_location": "250"},
])
def test_bad_answers_return_400(client, db_session, answers):
    prop = _hoa(db_session, "Bad Rating HOA")
    assert _put(client, prop.id, 2026, answers, version=0).status_code == 400
    assert client.post(f"/hoa/{prop.id}/rating-index/score", json={"answers": answers}).status_code == 400


def test_percent_funded_may_pass_100(client, db_session):
    prop = _hoa(db_session, "Overfunded Rating HOA")
    r = _put(client, prop.id, 2026, {"res_funding": "148", "last_year_percent_funded": "151.5"}, version=0)
    assert r.status_code == 200, r.text
    assert r.json()["answers"]["res_funding"]["value"] == "148"


@pytest.mark.parametrize("body", [
    {"answers": []}, {"answers": ""}, {"answers": False}, {"answers": 0}, {"answers": None},
    {"answers": {}, "report": []}, {"answers": {}, "report": ""}, {"answers": {}, "report": 0},
])
def test_answers_and_report_must_be_objects(client, db_session, body):
    prop = _hoa(db_session, "Shape Rating HOA")
    report = {"prepared_for": "Board of Directors", "overview": "A quiet HOA."}
    assert _put(client, prop.id, 2026, {"prop_litigation": True}, version=0, report=report).status_code == 200

    url = f"/hoa/{prop.id}/rating-index?year=2026"
    assert client.put(url, json=body, headers={"If-Match": "1"}).status_code == 400
    if "report" not in body:
        assert client.post(f"/hoa/{prop.id}/rating-index/score?year=2026", json=body).status_code == 400
    kept = client.get(url).json()
    assert kept["version_int"] == 1
    assert kept["answers"]["prop_litigation"]["source"] == "manager"
    assert kept["report"] == report


def test_put_without_if_match_returns_428(client, db_session):
    prop = _hoa(db_session, "Unversioned Rating HOA")

    r = client.put(f"/hoa/{prop.id}/rating-index?year=2026", json={"answers": {"prop_litigation": True}})

    assert r.status_code == 428
    assert "Reload" in r.json()["detail"]
    assert client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["version_int"] == 0


def test_put_signed_out_returns_401_before_if_match(client, db_session):
    prop = _hoa(db_session, "Signed Out Rating HOA")
    client.headers.pop("Authorization")

    r = client.put(f"/hoa/{prop.id}/rating-index?year=2026", json={"answers": {}})

    assert r.status_code == 401


@pytest.mark.parametrize("year", [1, 1989, 2101])
def test_year_outside_1990_to_2100_is_rejected(client, db_session, year):
    prop = _hoa(db_session, "Year Rating HOA")
    db_session.add(HOASettings(property_id=prop.id, reserve_study_date="November 25, 2024"))
    db_session.commit()
    url = f"/hoa/{prop.id}/rating-index"

    assert client.get(f"{url}?year={year}").status_code == 422
    assert client.put(f"{url}?year={year}", json={"answers": {}}, headers={"If-Match": "0"}).status_code == 422
    assert client.post(f"{url}/score?year={year}", json={"answers": {}}).status_code == 422
    assert client.get(f"{url}/pdf?year={year}").status_code == 422


def test_unknown_hoa_returns_404(client):
    assert client.get("/hoa/9999999/rating-index").status_code == 404
    assert _put(client, 9999999, 2026, {}, version=0).status_code == 404
    assert client.post("/hoa/9999999/rating-index/score", json={"answers": {}}).status_code == 404


def test_pdf_renders_the_saved_rating(client, db_session):
    import io

    from pypdf import PdfReader

    prop = _hoa(db_session, "Elm Rating HOA", units=8, city="Mountain View", state="CA", portfolio_year=2027)
    saved = _put(client, prop.id, 2027, {"prop_litigation": True}, 0)
    assert saved.status_code == 200, saved.text
    total = saved.json()["result"]["total"]

    r = client.get(f"/hoa/{prop.id}/rating-index/pdf?year=2027")

    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == 'attachment; filename="elm-rating-hoa-2027-rating-index.pdf"'
    text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(r.content)).pages)
    assert "Elm Rating HOA" in text
    assert f"the aggregate rating for this HOA is: {total}" in text


def test_pdf_unknown_hoa_is_404(client):
    assert client.get("/hoa/987654/rating-index/pdf").status_code == 404


def test_pdf_charts_add_earlier_saved_years(client, db_session):
    import io

    from pypdf import PdfReader

    prop = _hoa(db_session, "Trend Rating HOA")
    assert _put(client, prop.id, 2025, {"prop_litigation": True}, 0).status_code == 200
    assert _put(client, prop.id, 2026, {"prop_litigation": True}, 0).status_code == 200

    r = client.get(f"/hoa/{prop.id}/rating-index/pdf?year=2026")

    assert r.status_code == 200, r.text
    text = " ".join(" ".join(page.extract_text() for page in PdfReader(io.BytesIO(r.content)).pages).split())
    assert "The following graph illustrates this rating for 2025–2026:" in text
    assert "86% 2025 79% 2026" in text  # the Property chart, one bar per saved year


def test_pdf_filename_slug_stops_at_80_characters(client, db_session):
    prop = _hoa(db_session, "Grand Estates " * 18)

    r = client.get(f"/hoa/{prop.id}/rating-index/pdf?year=2026")

    assert r.status_code == 200, r.text
    slug = ("grand-estates-" * 6)[:80]
    assert r.headers["content-disposition"] == f'attachment; filename="{slug}-2026-rating-index.pdf"'


@pytest.mark.parametrize("units, wording", [(8, "annual minutes"), (46, "quarterly minutes")])
def test_minutes_question_fits_the_hoa_size(client, db_session, units, wording):
    prop = _hoa(db_session, f"Minutes {units} Rating HOA", units=units)

    metrics = client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()["metrics"]

    question = next(m["question"] for m in metrics if m["id"] == "adm_minutes")
    assert wording in question
    assert ("quarterly" if units < 10 else "annual") not in question


def test_last_years_percent_funded_is_optional(client, db_session):
    prop = _hoa(db_session, "Optional Rating HOA")

    body = client.get(f"/hoa/{prop.id}/rating-index?year=2026").json()

    assert body["answers"]["last_year_percent_funded"]["source"] == "default"
    assert "last_year_percent_funded" not in body["unconfirmed"]
    assert "res_funding" in body["unconfirmed"]
