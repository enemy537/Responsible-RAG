"""
routes/__init__.py — Route aggregator
======================================
Imports and includes all sub-routers under a single top-level router.

Usage:
    from responsible_rag.api.routes import router
    app.include_router(router, prefix="/api/v1")
"""

from fastapi import APIRouter

from responsible_rag.api.routes.admin import admin_router
from responsible_rag.api.routes.auth import router as auth_router
from responsible_rag.api.routes.chat import router as chat_router
from responsible_rag.api.routes.feedback import router as feedback_router
from responsible_rag.api.routes.health import router as health_router
from responsible_rag.api.routes.profile import router as profile_router
from responsible_rag.api.routes.search import router as search_router

router = APIRouter()

# ── Health ────────────────────────────────────────────────────────────────────
router.include_router(health_router, prefix="/health", tags=["Health"])

# ── Auth ──────────────────────────────────────────────────────────────────────
router.include_router(auth_router, prefix="/auth", tags=["Auth"])

# ── Profile & Consent ─────────────────────────────────────────────────────────
router.include_router(profile_router, prefix="/profile", tags=["Profile"])

# ── Chat ──────────────────────────────────────────────────────────────────────
router.include_router(chat_router, prefix="/chat", tags=["Chat"])

# ── Search ────────────────────────────────────────────────────────────────────
router.include_router(search_router, prefix="/search", tags=["Search"])

# ── Feedback ──────────────────────────────────────────────────────────────────
router.include_router(feedback_router, prefix="/feedback", tags=["Feedback"])

# ── Admin ─────────────────────────────────────────────────────────────────────
router.include_router(admin_router, prefix="/admin", tags=["Admin"])
