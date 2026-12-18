from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.core.logging import setup_logging
from app.core.middleware import RequestLogMiddleware
from app.core.validation import validation_exception_handler
from app.routers.admin import router as admin_router
from app.routers.appointments import router as appointments_router
from app.routers.auth import router as auth_router
from app.routers.calendar import router as calendar_router
from app.routers.clinic_appointments import router as clinic_appointments_router
from app.routers.clinic_pets import router as clinic_pets_router
from app.routers.errors import too_many_attempts_handler
from app.routers.health import router as health_router
from app.routers.home import router as home_router
from app.routers.media import router as media_router
from app.routers.notifications import router as notifications_router
from app.routers.pets import router as pets_router
from app.routers.reminders import router as reminders_router
from app.routers.slots import router as slots_router
from app.routers.users import router as users_router
from app.routers.vets import router as vets_router
from app.services.rate_limit import TooManyAttemptsError

# Префикс /api: прокси фронта шлёт запросы как есть, cookie выставлена на /api/auth.
# export_openapi выносит его в servers, чтобы пути в openapi.json совпадали с клиентом фронта.
API_PREFIX = "/api"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    listener = setup_logging()
    yield
    listener.stop()  # дописывает то, что осталось в очереди


app = FastAPI(title="PAWCHITO", lifespan=lifespan)
app.add_middleware(RequestLogMiddleware)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(TooManyAttemptsError, too_many_attempts_handler)

app.include_router(health_router)
app.include_router(media_router)
app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(users_router, prefix=API_PREFIX)
app.include_router(admin_router, prefix=API_PREFIX)
app.include_router(vets_router, prefix=API_PREFIX)
app.include_router(pets_router, prefix=API_PREFIX)
app.include_router(slots_router, prefix=API_PREFIX)
app.include_router(appointments_router, prefix=API_PREFIX)
app.include_router(clinic_appointments_router, prefix=API_PREFIX)
app.include_router(clinic_pets_router, prefix=API_PREFIX)
app.include_router(notifications_router, prefix=API_PREFIX)
app.include_router(reminders_router, prefix=API_PREFIX)
app.include_router(calendar_router, prefix=API_PREFIX)
app.include_router(home_router, prefix=API_PREFIX)

