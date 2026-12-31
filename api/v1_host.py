"""Explicit independent v1 API entry: authenticated reads, no runtime discovery.

Use ``uvicorn api.v1_host:create_from_environment --factory`` with an explicit
OCEAN_V1_HOST_CONFIG file and prefixed credential variables. This module never
imports api.main, opens the legacy default database, migrates, creates tables,
starts background work or loads scientific fixtures. A trusted host may supply
real policy-bound services programmatically; absent services stay unavailable.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
import json
import logging
import math
import os
from pathlib import Path
import re
import time
from typing import Literal

from anyio.lowlevel import checkpoint
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import jwt
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool

from api.auth import (
    AuthenticationFailure, CurrentUser, current_user_from_model, normalize_email,
    route_permission,
)
from api.catalogue_browser_routes import router as browser_router
from api.catalogue_routes import router as catalogue_router
from api.source_register_routes import router as sources_router
from api.catalogue_summary_routes import router as summary_router
from api import ctd_routes
from api import edna_routes
from api import user_data_routes
from api import user_data_station_routes
from api import v1_admin_routes as admin_routes
from api import v1_evaluation_routes as evaluation_routes
from api.rate_limit import InMemoryRateLimiter, PostgresRateLimiter, RateLimitPolicy, Uncounted, policy_for_request
from api.v1_runtime_routes import V1RuntimeConfiguration, router as runtime_router
from config import with_postgres_driver
from db.app_models import AppUser
from orchestration.catalogue_browser import CatalogueBrowser
from orchestration.catalogue_service import CatalogueService, FrozenCatalogueResolver
from orchestration.failures import kinds

logger = logging.getLogger('ocean.v1_host')
MIGRATION_HEAD = '20261223_0024'
# Earlier heads are still accepted so this API can roll out before a migration
# runs: before 0022 saved chats report unavailable, before 0023 administration does,
# before 0024 the My data tab stays hidden.
ACCEPTED_HEADS = frozenset({'20261027_0021', '20261202_0022', '20261203_0023', MIGRATION_HEAD})
MAX_REQUEST_BYTES = 1024 * 1024
READ_POST_PATHS = frozenset({
    '/catalogue/snapshots', '/catalogue/overview', '/catalogue/list', '/catalogue/open',
    '/catalogue/coverage', '/catalogue/query', '/catalogue/relationships', '/catalogue/analysis/get-published',
    '/catalogue/sources', '/catalogue/sources/files', '/catalogue/summary',
}) | edna_routes.PATHS
READ_POST_PATHS |= ctd_routes.PATHS


class HostConfigurationError(ValueError):
    """Credential-safe startup diagnostic; never contains a DSN or token."""


class V1HostSettings(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', frozen=True)
    version: Literal['ocean-v1-api-host-v1']
    project_id: str = Field(pattern=r'^ocean-v1-beta-[a-z0-9-]{1,20}$')
    site_id: str
    revision: str = Field(pattern=r'^[a-f0-9]{40}$')
    public_origin: Literal['https://oceaninfobio.com', 'https://beta.oceaninfobio.com', 'https://dev.oceaninfobio.com']
    database_name: str = Field(pattern=r'^ocean_v1_[a-z0-9_]+$')
    backend_hosts: tuple[str, ...]
    allowed_providers: tuple[Literal['google', 'oidc'], ...]
    internal_issuer: Literal['ocean-v1-frontend']
    internal_audience: Literal['ocean-v1-api']

    @model_validator(mode='after')
    def independent(self):
        if self.site_id != 'v1:' + self.project_id:
            raise ValueError('Exact independent site identity required')
        if not self.allowed_providers or len(set(self.allowed_providers)) != len(self.allowed_providers):
            raise ValueError('Explicit distinct provider allowlist required')
        if (not self.backend_hosts or len(set(self.backend_hosts)) != len(self.backend_hosts)
                or any(host not in {'127.0.0.1:8000', 'localhost:8000'} for host in self.backend_hosts)):
            raise ValueError('Explicit sidecar-only Host allowlist required')
        return self


@dataclass(frozen=True)
class V1ReadServices:
    catalogue_service: CatalogueService | None = None
    catalogue_browser: CatalogueBrowser | None = None

    def validate(self):
        if self.catalogue_service is not None and not isinstance(self.catalogue_service, CatalogueService):
            raise HostConfigurationError('Explicit typed v1 services required')
        if self.catalogue_browser is not None and not isinstance(self.catalogue_browser, CatalogueBrowser):
            raise HostConfigurationError('Explicit typed v1 services required')
        if self.catalogue_browser and self.catalogue_browser.service is not self.catalogue_service:
            raise HostConfigurationError('Catalogue browser binding mismatch')


def compose_read_services(*, snapshot_store, registrations, policy_resolver, snapshots,
                          discovery_policy, policy_revision, cursor_key):
    """Build catalogue read services from explicitly supplied, reviewed source authority."""
    if not registrations:
        raise HostConfigurationError('Explicit sealed registrations are required for configured catalogue access')
    catalogue = CatalogueService(resolver=FrozenCatalogueResolver(store=snapshot_store,
        policy_resolver=policy_resolver, registrations=registrations))
    browser = CatalogueBrowser(service=catalogue, snapshots=snapshots, permitted=discovery_policy,
        revision=policy_revision, cursor_key=cursor_key)
    return V1ReadServices(catalogue, browser)


def _schema_ready(session_factory, settings, *, allow_test=False):
    try:
        with session_factory() as session:
            bind = session.get_bind()
            if bind.dialect.name == 'postgresql':
                if session.execute(text('SELECT current_database()')).scalar_one() != settings.database_name:
                    raise HostConfigurationError('Independent database identity mismatch')
            elif not (allow_test and bind.dialect.name == 'sqlite'):
                raise HostConfigurationError('Production v1 host requires explicit PostgreSQL')
            heads = session.execute(text('SELECT version_num FROM alembic_version')).scalars().all()
            if len(heads) != 1 or heads[0] not in ACCEPTED_HEADS:
                raise HostConfigurationError('Explicit migration head is not ready')
            return bind, heads[0]
    except HostConfigurationError:
        raise
    except Exception:
        raise HostConfigurationError('Independent database schema is unavailable; run migrations separately') from None


def _authenticate(request, session_factory, settings, secret):
    if len(request.headers.getlist('authorization')) != 1:
        raise AuthenticationFailure(401, 'Authentication required')
    authorization = request.headers.get('authorization', '')
    scheme, _, token = authorization.partition(' ')
    if scheme.lower() != 'bearer' or not token or ' ' in token or len(token) > 8192:
        raise AuthenticationFailure(401, 'Authentication required')
    try:
        claims = jwt.decode(token, secret, algorithms=['HS256'], audience=settings.internal_audience,
            issuer=settings.internal_issuer, options={'require': ['exp', 'iat', 'iss', 'aud', 'sub',
                'email', 'provider', 'email_verified']})
        iat, exp = claims['iat'], claims['exp']
        if (type(iat) not in (int, float) or type(exp) not in (int, float)
                or not math.isfinite(iat) or not math.isfinite(exp)
                or not 0 < exp - iat <= 120 or claims['email_verified'] is not True
                or claims['iss'] != settings.internal_issuer or claims['aud'] != settings.internal_audience
                or claims['provider'] not in settings.allowed_providers
                or not isinstance(claims['email'], str)
                or not isinstance(claims['sub'], str) or not 1 <= len(claims['sub']) <= 255):
            raise ValueError('Invalid identity')
        email = normalize_email(claims['email'])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError, OverflowError):
        raise AuthenticationFailure(401, 'Invalid or expired identity token') from None
    try:
        with session_factory() as session:
            # An operator enrolls accounts in this independent database. Reads
            # never import or provision users from the legacy site or by email.
            user = session.scalar(select(AppUser).where(AppUser.auth_provider == claims['provider'],
                AppUser.auth_subject == claims['sub']))
            if user is None:
                user = _invited(session, claims, email)
                if user is not None:
                    return user
            if user is None or user.status != 'active' or user.email != email:
                raise AuthenticationFailure(403, 'This identity has no active v1 account')
            if user.role not in {'viewer', 'researcher', 'admin'} or user.account_type not in {'research', 'commercial', 'internal'}:
                raise AuthenticationFailure(403, 'This identity has no valid v1 role')
            _note_sign_in(session, user, claims)
            return current_user_from_model(user)
    except AuthenticationFailure:
        raise
    except Exception as failure:
        logger.error('sign-in check failed: %s', kinds(failure))
        raise AuthenticationFailure(503, 'Independent authentication store is unavailable') from None


SIGN_IN_INTERVAL = timedelta(minutes=15)


def _note_sign_in(session, user, claims):
    """Keep "last sign-in" (and a missing display name) current, at most one write per 15 minutes.

    Best effort: a failed write never blocks the request.
    """
    now = datetime.now(timezone.utc)
    last = user.last_login_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    name = claims.get('name') if isinstance(claims.get('name'), str) else None
    if last is not None and now - last < SIGN_IN_INTERVAL and (user.display_name or not name):
        return
    try:
        user.last_login_at = now
        if not user.display_name and name:
            user.display_name = name.strip()[:255] or None
        session.commit()
    except SQLAlchemyError:
        session.rollback()


def _invited(session, claims, email):
    """An administrator's pending invitation for this verified address becomes its account."""
    name = claims.get('name') if isinstance(claims.get('name'), str) else None
    try:
        return admin_routes.accept_invitation(session, provider=claims['provider'], subject=claims['sub'],
                                              email=email, name=name)
    except SQLAlchemyError as failure:
        # Without the admin grants (or on a race with a second sign-in) nobody is enrolled.
        logger.warning('invitation not accepted: %s', kinds(failure))
        session.rollback()
        return None


def _failure(status, code, message):
    return JSONResponse(status_code=status, content={'error': {'code': code, 'message': message}},
        headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})


def create_host_app(*, settings: V1HostSettings, session_factory, internal_secret: SecretStr,
                    services: V1ReadServices | None = None, _allow_test_sqlite=False, _owned_engine=None):
    """Compose trusted explicit dependencies. Only tests may request SQLite."""
    if not isinstance(settings, V1HostSettings) or not callable(session_factory):
        raise HostConfigurationError('Explicit validated settings and independent session factory required')
    if _allow_test_sqlite and os.environ.get('DEPLOYMENT_ENV') != 'test':
        raise HostConfigurationError('SQLite or synthetic host injection requires explicit test environment')
    if not isinstance(internal_secret, SecretStr) or len(internal_secret.get_secret_value()) < 32:
        raise HostConfigurationError('Independent signing secret requires at least 32 characters')
    bind, head = _schema_ready(session_factory, settings, allow_test=_allow_test_sqlite)
    services = services or V1ReadServices()
    if not isinstance(services, V1ReadServices):
        raise HostConfigurationError('Explicit v1 service bundle required')
    services.validate()
    limiter = InMemoryRateLimiter() if _allow_test_sqlite else PostgresRateLimiter(engine_factory=lambda: bind)
    from api import assistant_routes
    from api import chat_store_routes
    assistant_paths = (frozenset({assistant_routes.CHAT_PATH}) | chat_store_routes.PATHS
        if assistant_routes.enabled() else frozenset())

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            if _owned_engine is not None:
                await run_in_threadpool(_owned_engine.dispose)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    for name in services.__dataclass_fields__:
        setattr(app.state, name, getattr(services, name))
    app.state.v1_services = services
    initial = V1RuntimeConfiguration(site_id=settings.site_id, revision=settings.revision)
    capabilities = dict(initial.capabilities)
    if services.catalogue_service and services.catalogue_browser:
        capabilities['catalogue'] = 'ready'
    capabilities['administration'] = 'ready'
    if head == MIGRATION_HEAD:
        capabilities['data'] = 'ready'
    if capabilities['catalogue'] == 'ready' and assistant_paths:
        capabilities['research'] = 'ready'
    app.state.v1_runtime_configuration = V1RuntimeConfiguration(
        site_id=settings.site_id, revision=settings.revision, capabilities=capabilities)
    app.state.v1_host_settings = settings
    app.state.assistant_limiter = limiter
    app.state.chat_session_factory = session_factory

    @app.middleware('http')
    async def boundary(request, call_next):
        if len(request.headers.getlist('host')) != 1 or request.headers.get('host') not in settings.backend_hosts:
            return _failure(421, 'host_denied', 'Backend Host is not allowed')
        if request.query_params:
            return _failure(422, 'invalid_request', 'Query parameters are not accepted')
        if request.method in {'GET', 'HEAD'} and request.url.path == '/health/live':
            return JSONResponse({'status': 'live', 'execution_enabled': False})
        operation = 'request'
        try:
            user = await run_in_threadpool(_authenticate, request, session_factory, settings,
                internal_secret.get_secret_value())
            await checkpoint()
            if not ((request.method == 'GET' and request.url.path in {'/me', '/v1/runtime'})
                    or request.method == 'POST' and request.url.path in READ_POST_PATHS | assistant_paths | admin_routes.PATHS | evaluation_routes.PATHS | user_data_routes.PATHS | user_data_station_routes.PATHS):
                return _failure(403, 'readonly_stage', 'This action is unavailable in the read-only v1 stage')
            permission = route_permission(request.method, request.url.path)
            if permission is None or permission not in user.permissions:
                return _failure(403, 'access_denied', 'This identity cannot access the requested operation')
            if request.url.path.startswith('/research/') and not {'chat:use', 'data:read'} <= user.permissions:
                return _failure(403, 'access_denied', 'Research access is denied')
            operation = request.url.path  # one of OCEAN's own by now
            policy = policy_for_request(request.method, request.url.path) or RateLimitPolicy('v1_read', 240)
            retry = await run_in_threadpool(limiter.retry_after, subject=str(user.id), policy=policy)
            await checkpoint()
            if isinstance(retry, Uncounted):
                return _failure(503, 'limits_unavailable', 'Requests cannot be counted just now')
            if retry is not None:
                response = _failure(429, 'rate_limited', 'Request rate limit exceeded')
                response.headers['Retry-After'] = str(retry)
                return response
            if request.method == 'POST':
                chunks, size = [], 0
                maximum = user_data_routes.MAX_UPLOAD_BODY if request.url.path == user_data_routes.UPLOAD_PATH else MAX_REQUEST_BYTES
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > maximum:
                        return _failure(413, 'request_too_large', 'Request body exceeds the host limit')
                    chunks.append(chunk)
                request._body = b''.join(chunks)
            request.state.current_user = user
            response = await call_next(request)
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Content-Type-Options'] = 'nosniff'
            return response
        except AuthenticationFailure as exc:
            return _failure(exc.status_code, 'authentication_required' if exc.status_code == 401 else 'access_denied', exc.detail)
        except HostConfigurationError:
            return _failure(503, 'host_configuration_unavailable', 'Read-only host configuration is unavailable')
        except Exception as failure:
            logger.error('%s failed: %s', operation, kinds(failure))
            return _failure(500, 'internal_error', 'Something went wrong')

    @app.get('/health/live')
    def live():
        return {'status': 'live', 'execution_enabled': False}

    @app.get('/me')
    def me(request: Request):
        user: CurrentUser = request.state.current_user
        return {'id': str(user.id), 'email': user.email, 'display_name': user.display_name,
            'role': user.role, 'account_type': user.account_type, 'status': user.status,
            'permissions': sorted(user.permissions), 'auth_provider': user.auth_provider}

    for router in (runtime_router, catalogue_router, browser_router, sources_router, summary_router, edna_routes.router, admin_routes.router, evaluation_routes.router, user_data_routes.router):
        app.include_router(router)
    app.include_router(ctd_routes.router)
    app.include_router(user_data_station_routes.router)
    if assistant_paths:
        app.include_router(assistant_routes.router)
        app.include_router(chat_store_routes.router)
    return app


def _unique(items):
    result = {}
    for name, value in items:
        if name in result:
            raise HostConfigurationError('Duplicate host configuration key')
        result[name] = value
    return result


def catalogue_services_from_environment(settings, secret, environ):
    """Bind only an explicitly configured, operator-owned catalogue inventory.

    Missing configuration retains the existing unavailable-service behavior. The
    context and research modes keep reading the retained catalogue activation
    written for them; they no longer enable any research execution.
    """
    path = environ.get('OCEAN_V1_CATALOGUE_CONFIG')
    mode = environ.get('OCEAN_V1_CATALOGUE_MODE', 'empty')
    if path is None:
        return None
    from api.v1_catalogue_host import load_empty_catalogue, load_snapshot_catalogue
    if mode not in {'empty', 'sealed-gcs-v1', 'sealed-gcs-context-v1', 'sealed-gcs-research-v1'}:
        raise HostConfigurationError('Explicit supported catalogue mode required')
    key = hmac.digest(secret.get_secret_value().encode('utf-8'),
        b'ocean-v1-beta:catalogue-discovery-cursor:v1', 'sha256')
    loader = load_empty_catalogue if mode == 'empty' else load_snapshot_catalogue
    kwargs = {'context_retention': True} if mode in {'sealed-gcs-context-v1', 'sealed-gcs-research-v1'} else {}
    if mode == 'sealed-gcs-research-v1':
        kwargs['research_retention'] = True
    catalogue, browser = loader(path, project_id=settings.project_id,
        site_id=settings.site_id, cursor_key=key, **kwargs)
    return V1ReadServices(catalogue_service=catalogue, catalogue_browser=browser)


def create_from_environment():
    """Separate production factory: never reads DATABASE_URL or api.main."""
    engine, step = None, 'settings'
    try:
        path = Path(os.environ['OCEAN_V1_HOST_CONFIG'])
        if not path.is_absolute() or path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError('Explicit bounded configuration required')
        document = json.loads(path.read_text(), object_pairs_hook=_unique,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid constant')))
        # JSON arrays become immutable tuples only in this trusted decoding step.
        for name in ('backend_hosts', 'allowed_providers'):
            if type(document.get(name)) is not list:
                raise ValueError('Explicit list required')
            document[name] = tuple(document[name])
        settings = V1HostSettings.model_validate(document)
        dsn = with_postgres_driver(os.environ['OCEAN_V1_DATABASE_URL'])
        parsed = make_url(dsn)
        socket = parsed.query.get('host')
        target_allowed = (
            parsed.host in {None, ''} and isinstance(socket, str)
            and re.fullmatch(r'/cloudsql/' + re.escape(settings.project_id) + r':[a-z0-9-]+:[a-z0-9-]+', socket)
        ) if socket is not None else parsed.host in {'127.0.0.1', 'localhost'}
        if (parsed.get_backend_name() != 'postgresql' or parsed.database != settings.database_name
                or not parsed.username or not parsed.username.startswith('ocean_v1_') or not target_allowed):
            raise ValueError('Explicit independent PostgreSQL target required')
        # Socket/connector loopback targets still use the explicitly named beta
        # database/user. Direct public or legacy SQL endpoints are not accepted.
        secret = SecretStr(os.environ['OCEAN_V1_INTERNAL_AUTH_SECRET'])
        engine = create_engine(dsn, pool_pre_ping=True, hide_parameters=True,
            connect_args={'connect_timeout': 10, 'options': '-c statement_timeout=60000 -c lock_timeout=20000'})
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        started = time.monotonic()
        step = 'stored catalogue'
        services = catalogue_services_from_environment(settings, secret, os.environ)
        # uvicorn's own logger, so that it shows beside its start messages: the first visitor waits for this.
        logging.getLogger('uvicorn.error').info('Stored catalogue checked in %.1f s', time.monotonic() - started)
        step = 'database and application'
        app = create_host_app(settings=settings, session_factory=factory, internal_secret=secret,
            services=services, _owned_engine=engine)
        app.state.v1_owned_engine = engine
        return app
    except Exception as failure:
        # Only the kinds of error: their texts could hold settings.
        kinds, cause = [], failure
        while cause is not None and len(kinds) < 8:
            kinds.append(type(cause).__name__)
            cause = cause.__cause__ or cause.__context__
        logging.getLogger('uvicorn.error').error('OCEAN could not start: %s failed (%s)', step, ' < '.join(kinds))
        if engine is not None:
            engine.dispose()
        raise HostConfigurationError('Independent v1 host startup rejected; check explicit configuration and migration readiness') from None
