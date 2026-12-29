"""People administration for the v1 beta: invitations, accounts and the activity log.

All routes are POST with a small JSON body (the v1 host forwards no query strings)
and need ``users:manage``. No email is ever sent: an invitation only lets that
Google address create its account on first sign-in (see ``accept_invitation``).

- /admin/users/list          {}                                   -> {"users", "invitations", "self_id"};
  each user with the number and size of their own datasets, and nothing else about them
- /admin/users/update        {"id", "role"?, "status"?}           -> {"user"}
- /admin/users/activity      {}                                   -> {"events"}
- /admin/invitations/create  {"email", "role", "account_type", "expires_in_days"} -> {"invitation"}
- /admin/invitations/revoke  {"id"}                               -> {"invitation"}

Every change writes an ``audit_event``. An administrator cannot demote or suspend
themselves, and no change may leave the beta without an active administrator.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

from api.auth import current_user_from_model, get_current_user, normalize_email
from db.app_models import AppUser, AuditEvent, UserDataset, UserDatasetFile, UserInvitation

logger = logging.getLogger("ocean.admin")
router = APIRouter(prefix="/admin", tags=["admin"])
PATHS = frozenset({"/admin/users/list", "/admin/users/update", "/admin/users/activity",
                   "/admin/invitations/create", "/admin/invitations/revoke"})
LIST_LIMIT = 500
SATELLITE = "satellite"  # as in user_data_routes: values OCEAN looked up, not a file of the person's
ACTIVITY_LIMIT = 200
Role = Literal["viewer", "researcher", "admin"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(_Strict):
    pass


class UpdateUser(_Strict):
    id: uuid.UUID
    role: Optional[Role] = None
    status: Optional[Literal["active", "suspended"]] = None


class CreateInvitation(_Strict):
    email: str = Field(min_length=3, max_length=320)
    role: Role = "researcher"
    account_type: Literal["research", "commercial", "internal"] = "internal"
    expires_in_days: int = Field(default=14, ge=1, le=90)


class RevokeInvitation(_Strict):
    id: uuid.UUID


class AdminError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _user(user: AppUser) -> dict:
    return {"id": str(user.id), "email": user.email, "display_name": user.display_name, "role": user.role,
            "account_type": user.account_type, "status": user.status,
            "created_at": _iso(user.created_at), "last_login_at": _iso(user.last_login_at)}


def _invitation(invitation: UserInvitation, now: datetime) -> dict:
    expires = invitation.expires_at if invitation.expires_at.tzinfo else invitation.expires_at.replace(tzinfo=timezone.utc)
    status = "expired" if invitation.status == "pending" and expires <= now else invitation.status
    return {"id": str(invitation.id), "email": invitation.email, "role": invitation.role,
            "account_type": invitation.account_type, "status": status, "expires_at": _iso(expires),
            "accepted_at": _iso(invitation.accepted_at), "created_at": _iso(invitation.created_at)}


def _audit(session, actor_id, action: str, target_type: str, target_id: str, metadata: dict) -> None:
    session.add(AuditEvent(actor_user_id=actor_id, action=action, target_type=target_type,
                           target_id=target_id, metadata_json=metadata))


def _active_admins(session) -> int:
    return session.scalar(select(func.count()).select_from(AppUser)
                          .where(AppUser.role == "admin", AppUser.status == "active")) or 0


def list_people(session, actor) -> dict:
    now = datetime.now(timezone.utc)
    users = session.scalars(select(AppUser).order_by(AppUser.created_at.desc()).limit(LIST_LIMIT)).all()
    invitations = session.scalars(select(UserInvitation).order_by(UserInvitation.created_at.desc()).limit(LIST_LIMIT)).all()
    # Sizes as on the person's own page; never a name, a place or anything else from a dataset.
    datasets = dict(session.execute(select(UserDataset.user_id, func.count()).group_by(UserDataset.user_id)).all())
    sizes = dict(session.execute(select(UserDatasetFile.user_id, func.sum(UserDatasetFile.size_bytes))
                                 .where(UserDatasetFile.role != SATELLITE).group_by(UserDatasetFile.user_id)).all())
    return {"users": [{**_user(u), "own_data": {"datasets": datasets.get(u.id, 0), "bytes": int(sizes.get(u.id) or 0)}} for u in users], "invitations": [_invitation(i, now) for i in invitations],
            "self_id": str(actor.id)}


def update_user(session, actor, body: UpdateUser) -> dict:
    if body.role is None and body.status is None:
        raise AdminError(422, "invalid_request", "Nothing to change")
    if body.id == actor.id and ((body.role not in (None, "admin")) or body.status == "suspended"):
        raise AdminError(409, "self_change_denied", "You cannot remove your own administrator access")
    # One change at a time, so that two together can't leave OCEAN without an administrator.
    session.scalars(select(AppUser).where(AppUser.role == "admin").order_by(AppUser.id).with_for_update()).all()
    user = session.get(AppUser, body.id)
    if user is None:
        raise AdminError(404, "not_found", "Account not found")
    changes = {}
    for field in ("role", "status"):
        value = getattr(body, field)
        if value is not None and value != getattr(user, field):
            changes[field] = {"from": getattr(user, field), "to": value}
            setattr(user, field, value)
    if not changes:
        return {"user": _user(user)}
    session.flush()
    if _active_admins(session) < 1:
        raise AdminError(409, "last_admin", "OCEAN needs at least one active administrator")
    _audit(session, actor.id, "admin.user_updated", "user", str(user.id), {"email": user.email, "changes": changes})
    session.flush()
    return {"user": _user(user)}


def create_invitation(session, actor, body: CreateInvitation) -> dict:
    try:
        email = normalize_email(body.email)
    except ValueError as exc:
        raise AdminError(422, "invalid_email", str(exc)) from None
    now = datetime.now(timezone.utc)
    if session.scalar(select(AppUser).where(AppUser.email == email)):
        raise AdminError(409, "already_member", "This person already has an account")
    invitation = session.scalar(select(UserInvitation).where(UserInvitation.email == email))
    if invitation is None:
        invitation = UserInvitation(email=email)
        session.add(invitation)
    invitation.role, invitation.account_type, invitation.status = body.role, body.account_type, "pending"
    invitation.invited_by_user_id = actor.id
    invitation.expires_at = now + timedelta(days=body.expires_in_days)
    invitation.accepted_at = None
    session.flush()
    _audit(session, actor.id, "admin.invitation_created", "invitation", str(invitation.id),
           {"email": email, "role": body.role, "account_type": body.account_type, "expires_in_days": body.expires_in_days})
    session.flush()
    return {"invitation": _invitation(invitation, now)}


def revoke_invitation(session, actor, body: RevokeInvitation) -> dict:
    now = datetime.now(timezone.utc)
    invitation = session.get(UserInvitation, body.id)
    if invitation is None:
        raise AdminError(404, "not_found", "Invitation not found")
    if invitation.status == "accepted":
        raise AdminError(409, "already_accepted", "This invitation was already used; suspend the account instead")
    if invitation.status != "revoked":
        invitation.status = "revoked"
        _audit(session, actor.id, "admin.invitation_revoked", "invitation", str(invitation.id), {"email": invitation.email})
        session.flush()
    return {"invitation": _invitation(invitation, now)}


def activity(session, actor) -> dict:
    rows = session.execute(
        select(AuditEvent, AppUser.email).outerjoin(AppUser, AppUser.id == AuditEvent.actor_user_id)
        .where(AuditEvent.action.like("admin.%") | AuditEvent.action.like("auth.%"))
        .order_by(AuditEvent.created_at.desc()).limit(ACTIVITY_LIMIT)).all()
    events = []
    for event, actor_email in rows:
        meta = event.metadata_json if isinstance(event.metadata_json, dict) else {}
        events.append({"id": str(event.id), "at": _iso(event.created_at), "action": event.action, "actor": actor_email,
                       "target_type": event.target_type, "target_id": event.target_id,
                       "email": meta.get("email") if isinstance(meta.get("email"), str) else None,
                       "changes": meta.get("changes") if isinstance(meta.get("changes"), dict) else None,
                       "role": meta.get("role") if isinstance(meta.get("role"), str) else None})
    return {"events": events}


OPERATIONS = {
    "/admin/users/list": (Empty, lambda s, a, b: list_people(s, a), False),
    "/admin/users/update": (UpdateUser, update_user, True),
    "/admin/users/activity": (Empty, lambda s, a, b: activity(s, a), False),
    "/admin/invitations/create": (CreateInvitation, create_invitation, True),
    "/admin/invitations/revoke": (RevokeInvitation, revoke_invitation, True),
}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def run(session_factory, path: str, raw: bytes, actor) -> JSONResponse:
    model, operation, writes = OPERATIONS[path]
    try:
        body = model.model_validate_json(raw or b"{}")
    except ValidationError:
        return _error(422, "invalid_request", "The request is not valid")
    try:
        with session_factory() as session:
            try:
                result = operation(session, actor, body)
                if writes:
                    session.commit()
                return JSONResponse(result)
            except BaseException:
                session.rollback()
                raise
    except AdminError as exc:
        return _error(exc.status, exc.code, exc.message)
    except IntegrityError:
        return _error(409, "conflict", "That change conflicts with an existing record")
    except DBAPIError as exc:
        # Before the admin grants migration the serving role cannot read or write these tables.
        if getattr(exc.orig, "pgcode", None) == "42501" or "permission denied" in str(exc.orig).lower():
            return _error(503, "admin_unavailable", "Administration needs a database update before it can be used")
        logger.exception("admin operation failed")
        return _error(503, "admin_unavailable", "Administration is unavailable")
    except SQLAlchemyError:
        logger.exception("admin operation failed")
        return _error(503, "admin_unavailable", "Administration is unavailable")


def _route(path: str):
    async def handler(request: Request):
        return await run_in_threadpool(run, request.app.state.chat_session_factory, path,
                                       await request.body(), get_current_user(request))
    return handler


for _path in OPERATIONS:
    router.add_api_route(_path.removeprefix("/admin"), _route(_path), methods=["POST"], name=_path)


def accept_invitation(session, *, provider: str, subject: str, email: str, name: Optional[str]):
    """First sign-in of an invited address: create the account and mark the invitation used.

    Returns the new CurrentUser, or None when there is no usable invitation. The
    caller has already verified the identity token (and that the email is verified).
    """
    now = datetime.now(timezone.utc)
    invitation = session.scalar(select(UserInvitation).where(UserInvitation.email == email))
    if invitation is None or invitation.status != "pending":
        return None
    expires = invitation.expires_at if invitation.expires_at.tzinfo else invitation.expires_at.replace(tzinfo=timezone.utc)
    if expires <= now or session.scalar(select(AppUser).where(AppUser.email == email)) is not None:
        return None
    user = AppUser(auth_provider=provider, auth_subject=subject, email=email,
                   display_name=(name or "").strip()[:255] or None, role=invitation.role,
                   account_type=invitation.account_type, status="active",
                   invited_by_user_id=invitation.invited_by_user_id, last_login_at=now)
    session.add(user)
    session.flush()
    invitation.status, invitation.accepted_at = "accepted", now
    _audit(session, user.id, "auth.invitation_accepted", "user", str(user.id),
           {"email": email, "role": invitation.role, "invitation_id": str(invitation.id)})
    session.commit()
    return current_user_from_model(user)
