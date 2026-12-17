"""Mỗi request xác minh JWT độc lập; không tạo session server."""

import time

import jwt
from fastapi import HTTPException, Request

from .config import Settings


def issue_token(settings: Settings, subject: str = "student", *, lifetime=None):
    now = int(time.time())
    if not subject.strip():
        raise ValueError("Subject must not be empty")
    return jwt.encode(
        {
            "sub": subject,
            "iat": now,
            "exp": now + (settings.token_seconds if lifetime is None else lifetime),
            "iss": settings.issuer,
            "aud": settings.audience,
        },
        settings.secret,
        algorithm="HS256",
    )


def authenticate(request: Request):
    parts = request.headers.get("Authorization", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise unauthorized()
    settings = request.app.state.settings
    try:
        claims = jwt.decode(
            parts[1],
            settings.secret,
            algorithms=["HS256"],
            issuer=settings.issuer,
            audience=settings.audience,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        if not isinstance(claims["sub"], str) or not claims["sub"].strip():
            raise jwt.InvalidTokenError("Invalid subject")
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    request.state.jwt_validated = True
    return claims["sub"]


def unauthorized():
    return HTTPException(
        status_code=401,
        detail="A valid Bearer token is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
