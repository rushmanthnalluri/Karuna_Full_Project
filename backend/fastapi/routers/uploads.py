import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from config import settings
from services.jwt_service import get_current_user

router = APIRouter(prefix="/upload", tags=["upload"])

UPLOAD_DIR = Path(getattr(settings, "UPLOAD_DIR", "uploads"))
BASE_URL = f"http://localhost:{settings.SERVER_PORT}"


@router.post("/image")
async def upload_image(
    file: UploadFile = File(...),
    current_user=Depends(get_current_user),
):
    """Upload a case image and return its public URL.

    Ported from com.karuna.controller.ImageUploadController. Metadata logging
    to MongoDB was dropped along with the Spring backend; the file itself is
    served from /uploads by the FastAPI app.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    original = file.filename or ""
    ext = original[original.rfind("."):] if "." in original else ".jpg"
    filename = f"{uuid.uuid4()}{ext}"
    dest = UPLOAD_DIR / filename

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="File is empty")
    dest.write_bytes(contents)

    image_url = f"{BASE_URL}/uploads/{filename}"
    return {"imageUrl": image_url, "filename": filename}


def mount_static(app) -> None:
    """Serve uploaded files at /uploads (called from main.py)."""
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
