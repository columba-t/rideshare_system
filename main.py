import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.database import SessionLocal
from app.exceptions import AppError
from app.logging_config import setup_logging
from app.routes import analytics, bookings, trips, users

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Rideshare API",
    version="1.0.0",
    description="Сервис поиска попутчиков: пользователи, поездки, бронирования, аналитика.",
)

app.include_router(users.router)
app.include_router(trips.router)
app.include_router(bookings.router)
app.include_router(analytics.router)


@app.exception_handler(AppError)
def app_error_handler(request: Request, exc: AppError):
    logger.warning("App error on %s: %s", request.url.path, exc.message)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/health", tags=["service"])
def health():
    db_ok = True
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}
