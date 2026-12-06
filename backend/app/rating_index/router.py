"""GET / PUT /hoa/{hoa_id}/rating-index, POST .../score and GET .../pdf for the Rating Index screen.

Plain `def` handlers: the budget compile and the WeasyPrint render block, so FastAPI runs them
in its thread pool instead of on the event loop."""

import re
from datetime import date
from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ..ai_implementation.db import get_session
from ..ai_implementation.db.models import Property
from ..auth.dependencies import get_current_user
from ..optimistic_lock import parse_if_match
from . import service
from .report import render_report

router = APIRouter(prefix="/hoa", tags=["Rating Index"])


def _require_hoa(session: Session, hoa_id: int) -> None:
    if not session.query(Property).filter_by(id=hoa_id).one_or_none():
        raise HTTPException(status_code=404, detail=f"HOA not found: {hoa_id}")


@router.get("/{hoa_id}/rating-index")
def get_rating_index(
    hoa_id: int,
    year: Optional[int] = Query(default=None),
    session: Session = Depends(get_session),
    current_user: dict = Depends(get_current_user),  # noqa: ARG001
):
    _require_hoa(session, hoa_id)
    return service.load_rating(session, hoa_id, year)


@router.put("/{hoa_id}/rating-index")
def put_rating_index(
    hoa_id: int,
    year: Optional[int] = Query(default=None),
    payload: dict = Body(...),
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
    current_user: dict = Depends(get_current_user),  # noqa: ARG001
):
    _require_hoa(session, hoa_id)
    version = parse_if_match(if_match) if if_match is not None else None
    try:
        return service.save_rating(session, hoa_id, year, version, payload)
    except service.StaleRating:
        raise HTTPException(
            status_code=412,
            detail="This rating changed since you opened it. Reload to see the current answers.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{hoa_id}/rating-index/score")
def score_rating_index(
    hoa_id: int,
    year: Optional[int] = Query(default=None),
    payload: dict = Body(...),
    session: Session = Depends(get_session),
    current_user: dict = Depends(get_current_user),  # noqa: ARG001
):
    _require_hoa(session, hoa_id)
    try:
        return service.preview_rating(session, hoa_id, year, payload.get("answers") or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/{hoa_id}/rating-index/pdf")
def get_rating_index_pdf(
    hoa_id: int,
    year: Optional[int] = Query(default=None),
    session: Session = Depends(get_session),
    current_user: dict = Depends(get_current_user),  # noqa: ARG001
):
    _require_hoa(session, hoa_id)
    payload = service.load_rating(session, hoa_id, year)
    slug = re.sub(r"[^a-z0-9]+", "-", payload["hoa"]["name"].lower()).strip("-") or f"hoa-{hoa_id}"
    return Response(
        render_report(payload, generated_on=date.today()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{slug}-{payload["year"]}-rating-index.pdf"'},
    )
