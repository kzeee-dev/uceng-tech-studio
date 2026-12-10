"""Shared API test authentication.

Production requests always verify Supabase sessions. Existing endpoint tests use
an isolated synthetic account so they can exercise route behavior without a
live Supabase project. Security-specific tests override this fixture explicitly.
"""
from uuid import uuid4

import pytest

from app import main
from app.auth import AuthenticatedUser


@pytest.fixture(autouse=True)
def authenticated_test_account(monkeypatch):
    user = AuthenticatedUser(id=str(uuid4()), email="api-test@example.invalid")
    monkeypatch.setattr(main, "get_current_user", lambda authorization: user)
    return user
