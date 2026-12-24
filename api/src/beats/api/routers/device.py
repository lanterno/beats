"""Device API router — endpoints for ESP32 wall clock and daemon pairing."""

import base64
import hashlib
import os
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, get_args

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, BeforeValidator

from beats.api.dependencies import (
    BeatServiceDep,
    CurrentUserId,
    DeviceRegistrationRepoDep,
    PairingCodeRepoDep,
    ProjectServiceDep,
    TimerServiceDep,
)
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.notices import NoticesDep
from beats.api.rate_limits import session_key
from beats.api.routers.auth import UserRepoDep, get_session_manager, limiter, refuse_suspended
from beats.auth import device_access
from beats.domain.models import DeviceApp, DeviceRegistration, PairingCode, User

router = APIRouter(prefix="/api/device", tags=["device"])

# Same palette as the frontend (ui/client/entities/project/model/colors.ts)
PROJECT_COLORS = [
    "#5B9CF6",  # Blue
    "#34D399",  # Green
    "#FBBF24",  # Amber
    "#F87171",  # Red
    "#A78BFA",  # Purple
    "#F472B6",  # Pink
    "#22D3EE",  # Cyan
    "#FB923C",  # Orange
    "#818CF8",  # Indigo
    "#A3E635",  # Lime
]


def assign_color(project_id: str) -> str:
    """Replicate frontend color assignment."""
    h = sum(ord(c) for c in project_id)
    return PROJECT_COLORS[h % len(PROJECT_COLORS)]


def hex_to_rgb(hex_color: str) -> list[int]:
    """Convert hex color to [r, g, b]."""
    h = hex_color.lstrip("#")
    return [int(h[i : i + 2], 16) for i in (0, 2, 4)]


# Theme accent colors — mirrors ui/client/shared/lib/useTheme.ts
THEME_ACCENTS = {
    "ember": "#d4952a",
    "midnight": "#6699cc",
    "forest": "#66b366",
    "mono": "#999999",
    "sunset": "#e06040",
}


class DeviceStatusResponse(BaseModel):
    clocked_in: bool
    project_name: str | None = None
    project_id: str | None = None
    project_color_rgb: list[int] = [0, 0, 0]
    elapsed_minutes: int = 0
    daily_total_minutes: int = 0
    energy_level: int = 0  # 0-7 for energy meter LEDs
    theme_accent_rgb: list[int] = [212, 149, 42]  # Default ember


class DeviceFavoriteProject(BaseModel):
    id: str
    name: str
    color_rgb: list[int]


class DeviceHeartbeatRequest(BaseModel):
    battery_voltage: float | None = None
    wifi_rssi: int | None = None
    uptime_seconds: int | None = None


class DeviceHeartbeatResponse(BaseModel):
    battery_voltage: float | None = None
    wifi_rssi: int | None = None
    uptime_seconds: int | None = None
    last_seen: datetime | None = None


# The last heartbeat of each account's wall clock, in memory: a restart, or
# another instance, has none until the clock's next one.
_heartbeats: dict[str, DeviceHeartbeatResponse] = {}


@router.get("/status", response_model=DeviceStatusResponse)
async def get_device_status(
    timer_service: TimerServiceDep,
    beat_service: BeatServiceDep,
    theme: str = Query(default="ember"),
) -> DeviceStatusResponse:
    """Get timer state optimized for ESP32 wall clock firmware."""
    theme_hex = THEME_ACCENTS.get(theme, THEME_ACCENTS["ember"])
    theme_rgb = hex_to_rgb(theme_hex)

    active_beat = await timer_service.beat_repo.get_active()

    if not active_beat:
        # Calculate daily total even when not clocked in
        daily_minutes = await _get_daily_total_minutes(beat_service)
        energy = min(int(daily_minutes / 60), 7)
        return DeviceStatusResponse(
            clocked_in=False,
            daily_total_minutes=daily_minutes,
            energy_level=energy,
            theme_accent_rgb=theme_rgb,
        )

    # Timer is running
    project = await timer_service.project_repo.get_by_id(active_beat.project_id)
    elapsed = active_beat.duration
    elapsed_minutes = int(elapsed.total_seconds() / 60)
    daily_minutes = await _get_daily_total_minutes(beat_service)
    energy = min(int(daily_minutes / 60), 7)
    color_hex = project.color or assign_color(project.id or "")

    return DeviceStatusResponse(
        clocked_in=True,
        project_name=project.name,
        project_id=project.id,
        project_color_rgb=hex_to_rgb(color_hex),
        elapsed_minutes=elapsed_minutes,
        daily_total_minutes=daily_minutes,
        energy_level=energy,
        theme_accent_rgb=theme_rgb,
    )


@router.get("/favorites", response_model=list[DeviceFavoriteProject])
async def get_favorites(
    project_service: ProjectServiceDep,
) -> list[DeviceFavoriteProject]:
    """Get favorite (non-archived) projects for multi-project switching."""
    projects = await project_service.project_repo.list(archived=False)
    return [
        DeviceFavoriteProject(
            id=p.id or "",
            name=p.name,
            color_rgb=hex_to_rgb(p.color or assign_color(p.id or "")),
        )
        for p in projects[:9]  # Max 9 for firmware UI
    ]


class DeviceWeeklyDay(BaseModel):
    date: date
    minutes: int


class DeviceWeeklyResponse(BaseModel):
    """Last seven days of tracked minutes — purpose-built for the
    wall-clock's weekly bar display. Tiny payload (~7 × ~30 bytes)
    so the ESP32 doesn't have to parse the full /api/analytics/heatmap
    just to render seven bars."""

    days: list[DeviceWeeklyDay]


@router.get("/weekly", response_model=DeviceWeeklyResponse)
async def get_device_weekly(beat_service: BeatServiceDep) -> DeviceWeeklyResponse:
    """Last 7 days of total tracked minutes, oldest first."""
    today = date.today()
    days: list[DeviceWeeklyDay] = []
    # Six days ago through today, inclusive — seven days total.
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        beats = await beat_service.beat_repo.list(date_filter=d)
        total_seconds = sum(b.duration.total_seconds() for b in beats if not b.is_active)
        days.append(DeviceWeeklyDay(date=d, minutes=int(total_seconds / 60)))
    return DeviceWeeklyResponse(days=days)


@router.post("/heartbeat", response_model=DeviceHeartbeatResponse)
async def post_heartbeat(
    body: DeviceHeartbeatRequest, user_id: CurrentUserId
) -> DeviceHeartbeatResponse:
    """Receive a heartbeat from the account's wall clock. The daemon and the
    companion say hello here too, with no figures, which is no clock's."""
    heartbeat = DeviceHeartbeatResponse(**body.model_dump(), last_seen=datetime.now(UTC))
    if any(figure is not None for figure in body.model_dump().values()):
        _heartbeats[user_id] = heartbeat
    return heartbeat


@router.get("/heartbeat", response_model=DeviceHeartbeatResponse | None)
async def get_heartbeat(user_id: CurrentUserId) -> DeviceHeartbeatResponse | None:
    """The last heartbeat of the caller's own wall clock."""
    return _heartbeats.get(user_id)


# --- Pairing schemas ---


class PairCodeResponse(BaseModel):
    code: str
    expires_in_seconds: int = 300


def _known_app(app: object) -> object:
    """None for an app this version does not know, so that a newer one can still pair."""
    return app if app in get_args(DeviceApp) else None


class PairExchangeRequest(BaseModel):
    code: str
    device_name: str | None = None
    app: Annotated[DeviceApp | None, BeforeValidator(_known_app)] = None


class PairExchangeResponse(BaseModel):
    device_token: str
    device_id: str


class DeviceRegistrationResponse(BaseModel):
    id: str
    device_id: str
    device_name: str | None
    app: DeviceApp | None
    created_at: datetime
    last_seen: datetime | None


def _generate_pair_code() -> tuple[str, str]:
    """Generate a 6-char base-32 pairing code and its SHA-256 hash."""
    raw = base64.b32encode(os.urandom(4))[:6].decode()
    code_hash = hashlib.sha256(raw.encode()).hexdigest()
    return raw, code_hash


@router.post("/pair/code", response_model=PairCodeResponse)
@limiter.limit("10/minute", key_func=session_key)
async def generate_pair_code(
    request: Request,
    user_id: CurrentUserId,
    pairing_repo: PairingCodeRepoDep,
) -> PairCodeResponse:
    """Generate a short-lived pairing code. Takes a fresh sign-in: the device stays
    paired when the session that paired it is long over."""
    await require_fresh_sign_in(request, user_id, "pair a device")
    raw_code, code_hash = _generate_pair_code()
    pairing_code = PairingCode(
        user_id=user_id, code_hash=code_hash, auth_time=request.state.auth_time
    )
    await pairing_repo.create(pairing_code)
    return PairCodeResponse(code=raw_code)


def _signed_out_since(code: PairingCode, user: User) -> bool:
    """Whether a sign-out everywhere ended the session that made the code, by the
    rule the middleware has for the session itself. The code's own date would miss
    one that was on its way as the code was made."""
    cut = user.sessions_valid_after
    return cut is not None and code.auth_time < int(cut.timestamp())


@router.post("/pair/exchange", response_model=PairExchangeResponse)
@limiter.limit("10/minute")
async def exchange_pair_code(
    request: Request,
    body: PairExchangeRequest,
    pairing_repo: PairingCodeRepoDep,
    device_repo: DeviceRegistrationRepoDep,
    user_repo: UserRepoDep,
    notices: NoticesDep,
) -> PairExchangeResponse:
    """Exchange a pairing code for a long-lived device token (public endpoint).

    Rate-limited because the endpoint is unauthenticated and the pairing
    code is only ~30 bits of entropy (6 base32 chars). Without a limit,
    a peer on the same NAT could grind through the keyspace.
    """
    code_hash = hashlib.sha256(body.code.encode()).hexdigest()
    pairing_code = await pairing_repo.take(code_hash)
    user = await user_repo.get_by_id(pairing_code.user_id) if pairing_code else None
    if pairing_code is None or user is None or _signed_out_since(pairing_code, user):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or expired pairing code",
        )

    # A code made before a suspension must not mint a device token that
    # starts working the moment the suspension lifts. The code was real, so
    # the refusal reaches the account holder, not a guesser.
    refuse_suspended(user)

    # Create device registration
    device_id = str(uuid.uuid4())
    registration = DeviceRegistration(
        user_id=pairing_code.user_id,
        device_id=device_id,
        device_name=body.device_name,
        app=body.app,
    )
    await device_repo.create(registration)

    # Issue device token
    session_manager = get_session_manager()
    device_token = session_manager.create_device_token(pairing_code.user_id, device_id)

    if notices:
        await notices.tell(pairing_code.user_id, "device_paired")
    return PairExchangeResponse(device_token=device_token, device_id=device_id)


@router.get("/registrations", response_model=list[DeviceRegistrationResponse])
async def list_registrations(
    user_id: CurrentUserId,
    device_repo: DeviceRegistrationRepoDep,
) -> list[DeviceRegistrationResponse]:
    """List all active (non-revoked) device registrations for the current user."""
    registrations = await device_repo.list_by_user(user_id)
    return [
        DeviceRegistrationResponse(
            id=r.id or "",
            device_id=r.device_id,
            device_name=r.device_name,
            app=r.app,
            created_at=r.created_at,
            last_seen=r.last_seen,
        )
        for r in registrations
    ]


@router.delete("/registrations/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_registration(
    device_id: str,
    user_id: CurrentUserId,
    device_repo: DeviceRegistrationRepoDep,
) -> None:
    """Revoke a device registration, invalidating its device token."""
    revoked = await device_repo.revoke(device_id, user_id)
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Device registration not found",
        )
    # Drop the cached verdict so the next request from this device is refused
    # now rather than when the entry would have expired.
    device_access.forget(device_id)


async def _get_daily_total_minutes(beat_service: BeatServiceDep) -> int:
    """Calculate total tracked minutes for today."""
    today = date.today()
    beats = await beat_service.beat_repo.list(date_filter=today)
    total_seconds = sum(b.duration.total_seconds() for b in beats if not b.is_active)
    return int(total_seconds / 60)
