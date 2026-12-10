"""Shared API test authentication and tenant context.

Production requests verify Supabase sessions. API endpoint tests use a
synthetic account and its isolated tenant database without a live Supabase
project. Database-isolation unit tests deliberately run without an active
tenant so they can assert the default database path.
"""
from uuid import uuid4

import pytest

from app import main
from app.auth import AuthenticatedUser


@pytest.fixture(autouse=True)
def authenticated_test_account(monkeypatch, request):
    user = AuthenticatedUser(id=str(uuid4()), email="api-test@example.invalid")
    monkeypatch.setattr(main, "get_current_user", lambda authorization: user)
    if request.module.__name__.endswith("test_tenant_isolation"):
        yield user
        return

    tenant_token = main.set_database_tenant(user.id)
    try:
        yield user
    finally:
        main.reset_database_tenant(tenant_token)
