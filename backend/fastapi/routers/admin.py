from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.jwt_service import require_roles

router = APIRouter(prefix="/admin", tags=["admin"])

AI_SERVICE_URLS = [
    "http://ai-service:8000/retrain",
    "http://localhost:8000/retrain",
]


@router.post("/ai/retrain")
async def retrain_model(
    current_user=Depends(require_roles("ADMIN", "NGO")),
    db: AsyncSession = Depends(get_db),
):
    """Retrain the local triage model.

    Ported from com.karuna.controller.AdminController. The Spring version read
    feedback logs from MongoDB; the AI service now owns its training data, so
    this endpoint simply triggers the retrain job on the ai-service.
    """
    payload: List[Dict[str, Any]] = []
    last_error: Exception | None = None

    for url in AI_SERVICE_URLS:
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                response = await client.post(url, json=payload)
                if response.is_success:
                    return response.json()
        except Exception as exc:
            last_error = exc

    return {
        "status": "error",
        "message": "Failed to connect to local AI service for training: "
        + (str(last_error) if last_error else "unknown error"),
    }
