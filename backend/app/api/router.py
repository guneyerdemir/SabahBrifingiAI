from fastapi import APIRouter
from backend.app.api.upload import router as upload_router
from backend.app.api.reports import router as reports_router
from backend.app.api.settings import router as settings_router
from backend.app.api.erp import router as erp_router
from backend.app.api.smtp import router as smtp_router
from backend.app.api.automation import router as automation_router
from backend.app.api.calendar import router as calendar_router
from backend.app.api.retail import router as retail_router
from backend.app.api.auth import router as auth_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(upload_router)

api_router.include_router(reports_router)
api_router.include_router(settings_router)
api_router.include_router(erp_router)
api_router.include_router(smtp_router)
api_router.include_router(automation_router)
api_router.include_router(calendar_router)
api_router.include_router(retail_router)
