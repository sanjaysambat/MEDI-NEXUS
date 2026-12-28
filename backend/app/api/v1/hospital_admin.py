from fastapi import APIRouter
from app.core.dependencies import DB

router = APIRouter(prefix="/hospital-admin", tags=["Hospital Admin"])
