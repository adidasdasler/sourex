from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import models as _models  # noqa: F401  регистрирует все модели
from app.accounting import router as accounting
from app.admin import router as admin
from app.affiliates import router as affiliates
from app.api import health
from app.auth import router as auth
from app.billing import router as billing
from app.billing.providers import PaymentsUnavailable
from app.budget import router as budget
from app.business import router as business
from app.calculator import router as calculator
from app.carcheck import router as carcheck
from app.catalog import router as catalog
from app.clubs import router as clubs
from app.core.config import get_settings
from app.corporate import router as corporate
from app.delivery import router as delivery
from app.diagnosis import router as diagnosis
from app.export import router as export
from app.fiscal import router as fiscal
from app.garage import router as garage
from app.gifts import router as gifts
from app.installments import router as installments
from app.lists import router as lists
from app.notifications import router as notifications
from app.orders import router as orders
from app.partners import router as partners
from app.points import router as points
from app.public import router as public
from app.push import router as push
from app.recalls import router as recalls
from app.recognition import router as recognition
from app.reports import router as reports
from app.returns import router as returns
from app.reviews import router as reviews
from app.selection import router as selection
from app.stock import router as stock
from app.telegram import router as telegram
from app.tips import router as tips
from app.watches import router as watches


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Sourex API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api")

    @app.exception_handler(PaymentsUnavailable)
    async def _payments_off(_: Request, __: PaymentsUnavailable) -> JSONResponse:
        msg = "Онлайн-оплата подключается и скоро заработает. Напишите нам, оформим вручную."
        return JSONResponse({"detail": msg}, status_code=503)

    app.include_router(auth.router, prefix="/api")
    app.include_router(catalog.router, prefix="/api")
    app.include_router(billing.router, prefix="/api")
    app.include_router(garage.router, prefix="/api")
    app.include_router(orders.router, prefix="/api")
    app.include_router(delivery.router, prefix="/api")
    app.include_router(delivery.admin_router, prefix="/api")
    app.include_router(watches.router, prefix="/api")
    app.include_router(tips.router, prefix="/api")
    app.include_router(lists.router, prefix="/api")
    app.include_router(reviews.router, prefix="/api")
    app.include_router(recognition.router, prefix="/api")
    app.include_router(business.router, prefix="/api")
    app.include_router(calculator.router, prefix="/api")
    app.include_router(selection.router, prefix="/api")
    app.include_router(partners.router, prefix="/api")
    app.include_router(public.router, prefix="/api")
    app.include_router(push.router, prefix="/api")
    app.include_router(telegram.router, prefix="/api")
    app.include_router(gifts.router, prefix="/api")
    app.include_router(affiliates.router, prefix="/api")
    app.include_router(diagnosis.router, prefix="/api")
    app.include_router(budget.router, prefix="/api")
    app.include_router(accounting.router, prefix="/api")
    app.include_router(reports.router, prefix="/api")
    app.include_router(returns.router, prefix="/api")
    app.include_router(fiscal.router, prefix="/api")
    app.include_router(stock.router, prefix="/api")
    app.include_router(export.router, prefix="/api")
    app.include_router(corporate.router, prefix="/api")
    app.include_router(clubs.router, prefix="/api")
    app.include_router(installments.router, prefix="/api")
    app.include_router(carcheck.router, prefix="/api")
    app.include_router(recalls.router, prefix="/api")
    app.include_router(points.router, prefix="/api")
    app.include_router(notifications.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    return app


app = create_app()
