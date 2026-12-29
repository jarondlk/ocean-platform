"""Invite-only authentication and role-based authorization.

The browser authenticates with OIDC through the Next.js application. Next.js
then mints a very short-lived internal JWT for the FastAPI service. FastAPI
verifies that token and resolves role/status from PostgreSQL on every request,
so suspensions and role changes take effect immediately.
"""
from __future__ import annotations

import logging
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Dict, FrozenSet, Mapping, Optional

import jwt
from anyio.lowlevel import checkpoint
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

import config
from api.rate_limit import policy_for_request, rate_limiter
from db.app_models import AppUser, AuditEvent, UserInvitation
from db.connection import get_session


logger = logging.getLogger(__name__)

ROLE_PERMISSIONS: Dict[str, FrozenSet[str]] = {
    "viewer": frozenset(
        {
            "profile:read",
            "overview:read",
            "chat:use",
            "feedback:write",
            "evidence:search",
        }
    ),
    "researcher": frozenset(
        {
            "profile:read",
            "overview:read",
            "chat:use",
            "feedback:write",
            "evidence:search",
            "data:read",
            "data:export",
            "data:upload",
            "provenance:read",
            "evaluation:read",
            "evaluation:run",
            "classification:read",
            "classification:decide",
        }
    ),
    "admin": frozenset(
        {
            "profile:read",
            "overview:read",
            "chat:use",
            "feedback:write",
            "feedback:review",
            "feedback:export",
            "evidence:search",
            "data:read",
            "data:export",
            "data:upload",
            "provenance:read",
            "evaluation:read",
            "evaluation:run",
            "pipeline:read",
            "pipeline:execute",
            "database:read",
            "system:read",
            "users:manage",
            "retention:manage",
            "classification:read",
            "classification:apply",
        }
    ),
}

VALID_ROLES = frozenset(ROLE_PERMISSIONS)
# Permissions whose features call a language or embedding model; withheld when
# LEGACY_LLM_FEATURES is off.
LLM_PERMISSIONS = frozenset({"chat:use", "evaluation:run", "pipeline:execute"})


def llm_route(method: str, path: str) -> bool:
    """True for routes that call a language or embedding model (or start jobs that do)."""
    method = method.upper()
    if path in {"/chat", "/models", "/retrieve"}:
        return True
    if path.startswith("/chat/") and not path.startswith("/chat/interactions/"):
        return True
    return method == "POST" and (path.startswith("/evaluation/") or path.startswith("/pipeline/"))


def visible_permissions(permissions: FrozenSet[str]) -> FrozenSet[str]:
    """Permissions shown to the frontend: without model features when they are off."""
    if config.LEGACY_LLM_FEATURES:
        return permissions
    return permissions - LLM_PERMISSIONS
VALID_ACCOUNT_TYPES = frozenset({"research", "commercial", "internal"})
VALID_USER_STATUSES = frozenset({"active", "suspended"})
MOCK_CREDENTIALS_PROVIDER = "mock-credentials"


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    email: str
    display_name: Optional[str]
    role: str
    account_type: str
    status: str
    permissions: FrozenSet[str]
    auth_provider: str


class AuthenticationFailure(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if (
        len(email) > 320
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
    ):
        raise ValueError("A valid email address is required")
    return email


def permissions_for_role(role: str) -> FrozenSet[str]:
    try:
        return ROLE_PERMISSIONS[role]
    except KeyError as exc:
        raise ValueError(f"Unknown role: {role}") from exc


def current_user_from_model(user: AppUser) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        account_type=user.account_type,
        status=user.status,
        permissions=permissions_for_role(user.role),
        auth_provider=user.auth_provider,
    )


def _mock_login_identity(
    session: Session,
    claims: Mapping[str, Any],
    *,
    provider: str,
    subject: str,
    email: str,
    display_name: Optional[str],
) -> CurrentUser:
    try:
        enabled = config.mock_login_enabled()
    except config.SecurityConfigurationError as exc:
        raise AuthenticationFailure(
            503,
            "Authentication security configuration is invalid",
        ) from exc
    if not enabled:
        raise AuthenticationFailure(403, "Mock login is disabled")

    role = str(claims.get("mock_login_role") or "").strip().lower()
    expected_subject = f"mock-login:{role}"
    expected_email = f"{role}@mock.invalid"
    if (
        role not in VALID_ROLES
        or provider != MOCK_CREDENTIALS_PROVIDER
        or subject != expected_subject
        or email != expected_email
    ):
        raise AuthenticationFailure(401, "Mock login identity claims are invalid")

    now = datetime.now(timezone.utc)
    user = session.scalar(
        select(AppUser).where(
            AppUser.auth_provider == MOCK_CREDENTIALS_PROVIDER,
            AppUser.auth_subject == expected_subject,
        )
    )
    if user is None:
        email_owner = session.scalar(
            select(AppUser).where(AppUser.email == expected_email)
        )
        if email_owner is not None:
            raise AuthenticationFailure(
                403,
                "This mock email is already linked to another identity",
            )
        user = AppUser(
            # Preserve the legacy namespace so the rebrand does not create a
            # second database identity for an existing local mock account.
            id=uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"onagawa-rag:{expected_subject}",
            ),
            auth_provider=MOCK_CREDENTIALS_PROVIDER,
            auth_subject=expected_subject,
            email=expected_email,
            display_name=display_name or f"Mock {role.title()}",
            role=role,
            account_type="internal",
            status="active",
            last_login_at=now,
        )
        session.add(user)
        session.flush()
        return current_user_from_model(user)

    if user.email != expected_email:
        raise AuthenticationFailure(
            403,
            "The mock identity email no longer matches this account",
        )
    if user.status != "active":
        raise AuthenticationFailure(403, "This account is suspended")
    user.display_name = display_name or user.display_name
    last_login_at = user.last_login_at
    if last_login_at is not None and last_login_at.tzinfo is None:
        last_login_at = last_login_at.replace(tzinfo=timezone.utc)
    if (
        last_login_at is None
        or (now - last_login_at).total_seconds() >= 15 * 60
    ):
        user.last_login_at = now
    return current_user_from_model(user)


def _disabled_mode_user() -> CurrentUser:
    return CurrentUser(
        id=uuid.UUID(int=0),
        email="local-admin@invalid.test",
        display_name="Local development admin",
        role="admin",
        account_type="internal",
        status="active",
        permissions=ROLE_PERMISSIONS["admin"],
        auth_provider="disabled",
    )


def decode_internal_token(token: str) -> Mapping[str, Any]:
    secret = os.environ.get("INTERNAL_AUTH_SECRET", config.INTERNAL_AUTH_SECRET)
    if len(secret) < 32:
        raise AuthenticationFailure(
            503,
            "Authentication is not configured: INTERNAL_AUTH_SECRET must be at least 32 characters",
        )
    issuer = os.environ.get("INTERNAL_AUTH_ISSUER", config.INTERNAL_AUTH_ISSUER)
    audience = os.environ.get(
        "INTERNAL_AUTH_AUDIENCE",
        config.INTERNAL_AUTH_AUDIENCE,
    )
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience=audience,
            issuer=issuer,
            options={
                "require": [
                    "exp",
                    "iat",
                    "iss",
                    "aud",
                    "sub",
                    "email",
                    "provider",
                    "email_verified",
                ]
            },
        )
        issued_at = claims.get("iat")
        expires_at = claims.get("exp")
        if (
            not isinstance(issued_at, (int, float))
            or not isinstance(expires_at, (int, float))
            or expires_at <= issued_at
            or expires_at - issued_at > 120
        ):
            raise AuthenticationFailure(
                401,
                "Invalid or expired identity token",
            )
        return claims
    except AuthenticationFailure:
        raise
    except jwt.PyJWTError as exc:
        raise AuthenticationFailure(401, "Invalid or expired identity token") from exc


def resolve_identity(session: Session, claims: Mapping[str, Any]) -> CurrentUser:
    if claims.get("email_verified") is not True:
        raise AuthenticationFailure(403, "A verified provider email is required")

    provider = str(claims.get("provider") or "").strip()
    subject = str(claims.get("sub") or "").strip()
    if not provider or not subject:
        raise AuthenticationFailure(401, "Identity token is missing its provider subject")
    if len(provider) > 64 or len(subject) > 255:
        raise AuthenticationFailure(401, "Identity token provider subject is invalid")
    try:
        email = normalize_email(str(claims.get("email") or ""))
    except ValueError as exc:
        raise AuthenticationFailure(401, str(exc)) from exc
    display_name = str(claims.get("name") or "").strip()[:255] or None
    if provider == MOCK_CREDENTIALS_PROVIDER:
        return _mock_login_identity(
            session,
            claims,
            provider=provider,
            subject=subject,
            email=email,
            display_name=display_name,
        )
    allowed_providers = {
        item.strip()
        for item in os.environ.get(
            "AUTH_ALLOWED_PROVIDERS",
            ",".join(config.AUTH_ALLOWED_PROVIDERS),
        ).split(",")
        if item.strip()
    }
    if provider not in allowed_providers:
        raise AuthenticationFailure(403, "This identity provider is not allowed")
    now = datetime.now(timezone.utc)

    user = session.scalar(
        select(AppUser).where(
            AppUser.auth_provider == provider,
            AppUser.auth_subject == subject,
        )
    )
    if user is not None:
        if user.email != email:
            raise AuthenticationFailure(
                403,
                "The provider email no longer matches this account",
            )
        if user.status != "active":
            raise AuthenticationFailure(403, "This account is suspended")
        user.display_name = display_name or user.display_name
        last_login_at = user.last_login_at
        if last_login_at is not None and last_login_at.tzinfo is None:
            last_login_at = last_login_at.replace(tzinfo=timezone.utc)
        if (
            last_login_at is None
            or (now - last_login_at).total_seconds() >= 15 * 60
        ):
            user.last_login_at = now
        return current_user_from_model(user)

    email_owner = session.scalar(select(AppUser).where(AppUser.email == email))
    if email_owner is not None:
        raise AuthenticationFailure(
            403,
            "This email is already linked to another provider identity",
        )

    invitation = session.scalar(
        select(UserInvitation).where(UserInvitation.email == email)
    )
    if invitation is None or invitation.status != "pending":
        raise AuthenticationFailure(403, "This account has not been invited")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise AuthenticationFailure(403, "This invitation has expired")

    user = AppUser(
        auth_provider=provider,
        auth_subject=subject,
        email=email,
        display_name=display_name,
        role=invitation.role,
        account_type=invitation.account_type,
        status="active",
        invited_by_user_id=invitation.invited_by_user_id,
        last_login_at=now,
    )
    session.add(user)
    session.flush()
    invitation.status = "accepted"
    invitation.accepted_at = now
    session.add(
        AuditEvent(
            actor_user_id=user.id,
            action="auth.invitation_accepted",
            target_type="user",
            target_id=str(user.id),
            metadata_json={
                "provider": provider,
                "invitation_id": str(invitation.id),
            },
        )
    )
    return current_user_from_model(user)


def authenticate_request(request: Request) -> CurrentUser:
    try:
        config.validate_security_configuration()
    except config.SecurityConfigurationError as exc:
        logger.error("Unsafe authentication configuration rejected: %s", exc)
        raise AuthenticationFailure(
            503,
            "Authentication security configuration is invalid",
        ) from exc

    auth_mode = os.environ.get("AUTH_MODE", config.AUTH_MODE).strip().lower()
    if auth_mode == "disabled":
        return _disabled_mode_user()
    if auth_mode != "required":
        raise AuthenticationFailure(503, f"Unsupported AUTH_MODE: {auth_mode}")

    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or " " in token:
        raise AuthenticationFailure(401, "Authentication required")
    if len(token) > 8192:
        raise AuthenticationFailure(401, "Invalid identity token")

    claims = decode_internal_token(token)
    try:
        with get_session() as session:
            return resolve_identity(session, claims)
    except AuthenticationFailure:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Authentication database lookup failed")
        raise AuthenticationFailure(
            503,
            "Authentication database is unavailable",
        ) from exc


def route_permission(method: str, path: str) -> Optional[str]:
    """Return the permission required for a known API route.

    ``None`` means no authorization policy matched and is denied by default.
    """
    method = method.upper()
    if path == "/v1/runtime":
        return "profile:read" if method == "GET" else None
    if path == "/research/assistant/chat":
        return "chat:use" if method == "POST" else None
    if path in {"/research/assistant/chats/list", "/research/assistant/chats/get",
                "/research/assistant/chats/save", "/research/assistant/chats/delete"}:
        return "chat:use" if method == "POST" else None
    if path.startswith("/my-data/"):
        return "data:upload" if method == "POST" and path in {
            "/my-data/list", "/my-data/create", "/my-data/upload", "/my-data/get",
            "/my-data/update", "/my-data/download", "/my-data/delete",
            "/my-data/sites", "/my-data/site", "/my-data/taxon", "/my-data/satellite", "/my-data/replace", "/my-data/casts", "/my-data/logger",
            "/my-data/stations", "/my-data/station", "/my-data/station-cast"} else None
    if path.startswith('/research/experiment-executions'):
        if method == 'POST' and path in {'/research/experiment-executions/cancel', '/research/experiment-executions/artifact'}:
            return 'data:export'
        if method == 'POST' and path in {'/research/experiment-executions/capability', '/research/experiment-executions/status', '/research/experiment-executions/events'}:
            return 'chat:use'
        return None
    if path.startswith("/research/experiments"):
        if method == "POST" and path in {
            "/research/experiments/create", "/research/experiments/revise", "/research/experiments/approve",
            "/research/experiments/dispatch", "/research/experiments/retry",
        }:
            return "data:export"
        if method == "POST" and path in {
            "/research/experiments/get", "/research/experiments/status", "/research/experiments/list", "/research/experiments/events",
        }:
            return "chat:use"
        return None
    if path.startswith(("/research/answers", "/research/evidence")):
        if method == "POST" and path in {
            "/research/answers/submit", "/research/answers/status", "/research/answers/events",
            "/research/answers/cancel", "/research/answers/list", "/research/evidence/list",
            "/research/evidence/open", "/research/evidence/page", "/research/evidence/export",
        }:
            return "data:export" if path == "/research/evidence/export" else "chat:use"
        return None
    if path.startswith("/research/runs"):
        if method == "POST" and path in {
            "/research/runs/submit", "/research/runs/status", "/research/runs/events",
            "/research/runs/cancel", "/research/runs/clarify", "/research/runs/continue",
            "/research/runs/list",
        }:
            return "chat:use"
        return None
    if path.startswith("/research/investigations"):
        if method == "POST" and path in {
            "/research/investigations/create", "/research/investigations/list",
            "/research/investigations/get", "/research/investigations/rename",
            "/research/investigations/archive", "/research/investigations/conversations/create",
            "/research/investigations/conversations/list", "/research/investigations/conversations/get",
            "/research/investigations/conversations/rename", "/research/investigations/context/get",
            "/research/investigations/context/change", "/research/investigations/refresh",
            "/research/investigations/operations/get", "/research/investigations/operations/retry",
        }:
            return "data:read"
        return None
    if path.startswith("/catalogue"):
        if method == "POST" and path in {
            "/catalogue/overview", "/catalogue/list", "/catalogue/open",
            "/catalogue/coverage", "/catalogue/query", "/catalogue/relationships",
            "/catalogue/analysis/get-published",
            "/catalogue/snapshots", "/catalogue/sources", "/catalogue/sources/files", "/catalogue/summary",
            "/catalogue/edna/sites", "/catalogue/edna/site", "/catalogue/edna/taxa", "/catalogue/edna/taxon",
            "/catalogue/edna/releases",
            "/catalogue/ctd/stations", "/catalogue/ctd/station", "/catalogue/ctd/cast",
        }:
            return "data:read"
        return None
    if path == "/me":
        return "profile:read"
    if path == "/overview/coverage" and method == "GET":
        return "overview:read"
    if path in {"/health", "/stats"}:
        return "overview:read"
    if path == "/models" or path == "/chat/capabilities":
        return "chat:use"
    if path == "/chat" and method == "POST":
        return "chat:use"
    if path == "/chat/filter-options" and method == "POST":
        return "chat:use"
    if path == "/chat/analysis-options" and method == "GET":
        return "chat:use"
    if path.startswith("/chat/interactions/"):
        return "feedback:write"
    if path.startswith("/classification-reviews"):
        if method == "GET":
            return "classification:read"
        if path.endswith("/preview") and method == "POST":
            return "classification:read"
        if path.endswith("/application") and method == "POST":
            return None
        return "classification:decide"
    if path == "/research-registry-reviews" or path.startswith("/research-registry-reviews/"):
        if method == "GET" or (method == "POST" and path.endswith("/preview")):
            return "classification:read"
        if method == "POST" and path.endswith("/apply"):
            return "classification:apply"
        if method == "POST":
            return "classification:decide"
        return None
    if path == "/retrieve" or path == "/documents":
        return "evidence:search"
    if path.startswith('/data/edna/analysis/') and path.endswith('/export'):
        return 'data:export'
    if path.startswith('/data/edna/analysis/') and path.endswith('/provenance'):
        return 'provenance:read'
    if path.startswith("/data/") or path == "/analysis":
        return "data:read"
    if path.startswith("/explore/"):
        return "data:read"
    if path.startswith("/provenance/"):
        return "provenance:read"
    if path.startswith("/evaluation/"):
        return "evaluation:run" if method == "POST" else "evaluation:read"
    if path.startswith("/pipeline/"):
        return "pipeline:execute" if method == "POST" else "pipeline:read"
    if path.startswith("/database/") and method == "GET":
        return "database:read"
    if path == "/debug":
        return "system:read"
    if path.startswith("/admin/evaluation"):
        return "system:read"
    if path.startswith("/admin/users") or path.startswith("/admin/invitations"):
        return "users:manage"
    if path == "/admin/feedback/export":
        return "feedback:export"
    if path.startswith("/admin/feedback"):
        return "feedback:review"
    if path.startswith("/admin/retention"):
        return "retention:manage"
    if path.startswith("/docs") or path in {"/redoc", "/openapi.json"}:
        return "system:read"
    return None


async def authorization_middleware(
    request: Request,
    call_next: Callable[..., Any],
):
    if request.method == "OPTIONS" or (
        request.method in {"GET", "HEAD"}
        and request.url.path == "/health/live"
    ):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    try:
        # Keep token resolution and the complete session lifetime in one worker.
        # Only the frozen identity crosses back to the event loop.
        user = await run_in_threadpool(authenticate_request, request)
        # AnyIO shields a running worker; honor pending cancellation once its
        # session closes, before continuing authorization or handler dispatch.
        await checkpoint()
        if not config.LEGACY_LLM_FEATURES and llm_route(request.method, request.url.path):
            raise AuthenticationFailure(404, "Not available on the legacy site")
        permission = route_permission(request.method, request.url.path)
        if permission is None:
            raise AuthenticationFailure(403, "Access to this route is denied")
        if permission not in user.permissions:
            raise AuthenticationFailure(
                403,
                f"Permission required: {permission}",
            )
        if request.url.path.startswith(("/research/runs", "/research/answers", "/research/evidence", "/research/experiments", "/research/experiment-executions")) and not {"chat:use", "data:read"} <= user.permissions:
            raise AuthenticationFailure(403, "Research access is denied")
        if config.production_like_environment():
            policy = policy_for_request(request.method, request.url.path)
            if policy is not None:
                # The limiter opens, consumes and closes its own connection.
                retry_after = await run_in_threadpool(
                    rate_limiter.retry_after,
                    subject=str(user.id),
                    policy=policy,
                )
                await checkpoint()
                if retry_after is not None:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Request rate limit exceeded"},
                        headers={
                            "Retry-After": str(retry_after),
                            "Cache-Control": "no-store",
                            "X-Content-Type-Options": "nosniff",
                        },
                    )
        request.state.current_user = user
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    except AuthenticationFailure as exc:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else {}
        content = {"detail": exc.detail}
        if request.url.path.startswith("/catalogue"):
            code, message = {
                401: ("authentication_required", "Authentication is required"),
                403: ("access_denied", "Catalogue access is denied"),
            }.get(exc.status_code, ("catalogue_unavailable", "Catalogue is unavailable"))
            content = {"error": {"code": code, "message": message}}
        if request.url.path.startswith("/research/investigations"):
            code, message = {
                401: ("authentication_required", "Authentication is required"),
                403: ("access_denied", "Investigation access is denied"),
            }.get(exc.status_code, ("investigations_unavailable", "Investigations are unavailable"))
            content = {"error": {"code": code, "message": message}}
        if request.url.path.startswith(("/research/runs", "/research/answers", "/research/evidence", "/research/experiments", "/research/experiment-executions")):
            code, message = {
                401: ("authentication_required", "Authentication is required"),
                403: ("access_denied", "Research access is denied"),
            }.get(exc.status_code, ("research_runs_unavailable", "Research history is unavailable"))
            content = {"error": {"code": code, "message": message}}
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
            headers={
                **headers,
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )


def get_current_user(request: Request) -> CurrentUser:
    user = getattr(request.state, "current_user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user
