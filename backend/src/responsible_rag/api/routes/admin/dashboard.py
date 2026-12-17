"""Admin dashboard statistics."""

from fastapi import APIRouter, Depends

from responsible_rag.api.deps import get_optional_alert_repository, get_source_service
from responsible_rag.api.schemas.common import StatsResponse
from responsible_rag.api.security import require_admin
from responsible_rag.api.services.source_service import SourceService
from responsible_rag.data.alerts import AlertRepository

router = APIRouter()


@router.get("/stats", response_model=StatsResponse)
def get_dashboard_stats(
    service: SourceService = Depends(get_source_service),
    alerts: AlertRepository = Depends(get_optional_alert_repository),
    admin: dict = Depends(require_admin),
):
    """Aggregate platform statistics for the dashboard.

    Source counts come from the ``sources`` table; an unreadable ``alerts``
    table only zeroes the alert count.
    """
    stats = service.get_stats()
    try:
        stats["unresolved_alerts"] = alerts.count_unresolved()
    except Exception:
        stats["unresolved_alerts"] = 0
    return StatsResponse(**stats)
