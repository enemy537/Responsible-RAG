"""
routes/admin/__init__.py — Admin sub-router
==============================================
Aggregates admin-only endpoints under a single prefix.

Usage:
    router.include_router(admin_router, prefix="/admin", tags=["Admin"])
"""

from fastapi import APIRouter

from responsible_rag.api.routes.admin.alerts import router as alerts_router
from responsible_rag.api.routes.admin.dashboard import router as dashboard_router
from responsible_rag.api.routes.admin.feedback import router as feedback_router
from responsible_rag.api.routes.admin.sources import router as sources_router
from responsible_rag.api.routes.admin.turns import router as turns_router
from responsible_rag.api.routes.admin.users import router as users_router

admin_router = APIRouter()

admin_router.include_router(dashboard_router, prefix="/dashboard", tags=["Admin"])
admin_router.include_router(sources_router, prefix="/sources", tags=["Admin"])
admin_router.include_router(users_router, prefix="/users", tags=["Admin"])
admin_router.include_router(alerts_router, prefix="/alerts", tags=["Admin"])
admin_router.include_router(feedback_router, prefix="/feedback", tags=["Admin"])
admin_router.include_router(turns_router, prefix="/turns", tags=["Admin"])
