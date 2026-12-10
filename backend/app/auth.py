"""Server-side Supabase access-token validation.

The browser may hold a Supabase session, but the API never trusts browser-supplied
user IDs. Each protected route must depend on get_current_user.
"""
from dataclasses import dataclass
from uuid import UUID
from typing import Any

import httpx
from fastapi import Header, HTTPException, status

from .config import settings


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str | None = None


def get_current_user(authorization: str | None = Header(default=None)) -> AuthenticatedUser:
    """Validate the bearer token with Supabase Auth and return its verified user."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login diperlukan.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token autentikasi tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    project_url = settings.supabase_url.rstrip("/")
    anon_key = settings.supabase_anon_key
    if not project_url or not anon_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Layanan autentikasi belum dikonfigurasi.",
        )

    try:
        response = httpx.get(
            f"{project_url}/auth/v1/user",
            headers={
                "apikey": anon_key,
                "Authorization": f"Bearer {token.strip()}",
            },
            timeout=8.0,
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Layanan autentikasi sementara tidak dapat dihubungi.",
        ) from exc

    if response.status_code == 401 or response.status_code == 403:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi tidak valid atau sudah kedaluwarsa.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Validasi sesi gagal. Coba lagi nanti.",
        )

    try:
        user: Any = response.json()
        user_id = user.get("id") if isinstance(user, dict) else None
        email = user.get("email") if isinstance(user, dict) else None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Respons autentikasi tidak dapat dibaca.",
        ) from exc

    if not isinstance(user_id, str) or not user_id.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identitas sesi tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        verified_id = str(UUID(user_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Format identitas akun tidak valid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return AuthenticatedUser(id=verified_id, email=email if isinstance(email, str) else None)
