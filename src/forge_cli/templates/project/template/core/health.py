"""Liveness and readiness routes."""

from fastapi import APIRouter
from sqlalchemy import text

from shared.responses import ResponseModel
from shared.types import SessionDep

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def live() -> ResponseModel[None]:
    return ResponseModel.ok(None, message="alive")


@router.get("/ready")
async def ready(db: SessionDep) -> ResponseModel[None]:
    await db.execute(text("SELECT 1"))
    return ResponseModel.ok(None, message="ready")
