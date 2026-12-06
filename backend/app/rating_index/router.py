"""GET / PUT /hoa/{hoa_id}/rating-index and POST .../score for the Rating Index screen."""

from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from ..ai_implementation.db import get_session
from ..ai_implementation.db.models import Property
from ..auth.dependencies import get_current_user
from ..optimistic_lock import parse_if_match
from . import service

router = APIRouter(prefix="/hoa", tags=["Rating Index"])


def _require_hoa(session: Session, hoa_id: int) -> None:
    if not session.query(Property).filter_by(id=hoa_id).one_or_none():
        raise HTTPException(status_code=404, detail=f"HOA not found: {hoa_id}")


@router.get("/{hoa_id}/rating-index")
async def get_rating_index(
    hoa_id: int,
    year: Optional[int] = Query(default=None),
    session: Session = Depends(get_session),
    current_user: dict = Depends(get_current_user),  # noqa: ARG001
):
    _require_hoa(session, hoa_id)
    return service.load_rating(session, hoa_id, year)


@router.put("/{hoa_id}/rating-index")
async def put_rating_index(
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
async def score_rating_index(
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
