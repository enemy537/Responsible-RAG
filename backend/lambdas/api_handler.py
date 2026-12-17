"""API Lambda entry point: FastAPI behind API Gateway HTTP API (payload v2) via Mangum.

The app, settings and clients are built at import time so they are reused across
invocations (and captured by SnapStart when it is enabled).

SnapStart: `snapshot_restore_py` is only present in the Lambda runtime. Locally the
import fails and the hooks are skipped, so this module stays importable anywhere.
"""

import logging

from mangum import Mangum

from responsible_rag.api import create_app

logger = logging.getLogger(__name__)

app = create_app()
handler = Mangum(app, lifespan="off")


def _after_restore() -> None:
    """Refresh state that must not outlive a snapshot: credentials and connections.

    boto3 clients and httpx pools created before the snapshot hold expired
    credentials and dead sockets after a restore. Drop the cached ones so the next
    call rebuilds them. `reset_clients` is provided by the adapters when they cache
    clients; a missing hook is simply skipped.
    """
    import importlib

    for module_name in ("responsible_rag.adapters.aws", "responsible_rag.adapters.embeddings",
                        "responsible_rag.rag.reranker"):
        try:
            reset = getattr(importlib.import_module(module_name), "reset_clients", None)
        except ImportError:
            continue
        if callable(reset):
            reset()
    logger.info("after_restore: clients reset")


try:
    from snapshot_restore_py import register_after_restore  # type: ignore[import-not-found]
except ImportError:  # local run, tests, uvicorn
    pass
else:
    register_after_restore(_after_restore)
