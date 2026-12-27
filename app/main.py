# from fastapi import FastAPI, Request
# from fastapi.responses import JSONResponse
# from app.api.routes.health import router as  health_router
# from app.api.routes.payments import router as payments_router
# from app.core.exceptions import (
#   CustomerNotFoundError,
#   IdempotencyConflictError,
# )

# app = FastAPI(
#   title="PayFlow",
#   description="Payment Processing Automation Engine",
#   version="1.0.0"
# )

# @app.get("/")
# async def home():
#   return {
#     "message": "PayFlow is running",
#     "status": "healthy"
#   }

# @app.exception_handler(CustomerNotFoundError)
# async def customer_not_found_handler(request: Request, exc: CustomerNotFoundError):
#   return JSONResponse(
#   status_code=404,
#   content={
#     "detail": str(exc)
#   }
# )

# @app.exception_handler(IdempotencyConflictError)
# async def idempotency_conflict_handler(request: Request, exc: IdempotencyConflictError):
#   return JSONResponse(
#   status_code=409,
#   content={"detail": str(exc)}
# )

# app.include_router(health_router)
# app.include_router(payments_router)




import asyncio
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes.health import router as health_router
from app.api.routes.payments import router as payments_router
from app.core.exceptions import (
    CustomerNotFoundError,
    IdempotencyConflictError,
)
from app.workers.outbox_maintenance_worker import OutboxMaintenanceWorker

logger = logging.getLogger(__name__)

MAINTENANCE_SHUTDOWN_TIMEOUT_SECONDS = 30


@asynccontextmanager
async def lifespan(app: FastAPI):
    existing_thread = getattr(
        app.state,
        "outbox_maintenance_thread",
        None,
    )

    if existing_thread is not None and existing_thread.is_alive():
        raise RuntimeError(
            "Outbox maintenance worker is already running for this application."
        )

    maintenance_worker = OutboxMaintenanceWorker()

    worker_thread = threading.Thread(
        target=maintenance_worker.run_forever,
        name="outbox-maintenance-worker",
        daemon=False,
    )

    app.state.outbox_maintenance_worker = maintenance_worker
    app.state.outbox_maintenance_thread = worker_thread

    worker_thread.start()

    logger.info("PayFlow application started.")
    logger.info(
        "Outbox publisher worker disabled: "
        "no production publisher configured."
    )

    try:
        yield
    finally:
        logger.info("Stopping Outbox maintenance worker.")

        maintenance_worker.stop()

        await asyncio.to_thread(
            worker_thread.join,
            MAINTENANCE_SHUTDOWN_TIMEOUT_SECONDS,
        )

        if worker_thread.is_alive():
            logger.error(
                "Outbox maintenance worker did not stop within %s seconds. "
                "An active database operation may still be running.",
                MAINTENANCE_SHUTDOWN_TIMEOUT_SECONDS,
            )
        else:
            logger.info("Outbox maintenance worker stopped.")

        logger.info("PayFlow application shutdown completed.")


app = FastAPI(
    title="PayFlow",
    description="Payment Processing Automation Engine",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/")
async def home():
    return {
        "message": "PayFlow is running",
        "status": "healthy",
    }


@app.exception_handler(CustomerNotFoundError)
async def customer_not_found_handler(
    request: Request,
    exc: CustomerNotFoundError,
):
    return JSONResponse(
        status_code=404,
        content={"detail": str(exc)},
    )


@app.exception_handler(IdempotencyConflictError)
async def idempotency_conflict_handler(
    request: Request,
    exc: IdempotencyConflictError,
):
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc)},
    )


app.include_router(health_router)
app.include_router(payments_router)
