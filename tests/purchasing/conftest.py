from datetime import date

import pytest
from app.services.purchasing.order_service import PurchaseOrderService
from tests.purchasing.helpers import DAY
from tests.domain_fixtures import db


@pytest.fixture(autouse=True)
def purchasing_date(monkeypatch):
    class PlanningDate(date):
        @classmethod
        def today(cls):
            return DAY

    monkeypatch.setattr("app.services.purchasing.order_service.date", PlanningDate)


@pytest.fixture
def service(db):
    return PurchaseOrderService(db, 1, "full", 7)
