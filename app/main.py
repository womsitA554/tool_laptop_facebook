"""FastAPI application and REST API for the semi-automatic Facebook laptop sales assistant."""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.database import (
    DEFAULT_SETTINGS,
    close_pools,
    execute_batch_selects,
    generate_next_sku,
    get_db,
    get_db_path,
    init_db,
    is_postgres_mode,
    is_transient_pg_error,
    load_settings,
    now_iso,
)
from app.models import (
    AuthCredentials,
    ChangePasswordRequest,
    CompletePostRequest,
    GroupCreate,
    GroupUpdate,
    LaptopCreate,
    LaptopUpdate,
    LoginCredentials,
    RenderPreviewRequest,
    ScheduleCreate,
    ScheduleUpdate,
    SettingsUpdate,
    SmartGenerateRequest,
    TemplateCreate,
    TemplateUpdate,
)
from app.services.auth import (
    SESSION_COOKIE_NAME,
    USERNAME_RE,
    create_session_token,
    get_cached_user,
    get_or_create_secret_key,
    hash_password,
    invalidate_user_cache,
    set_cached_user,
    verify_password,
    verify_session_token,
)
from app.services.os_actions import (
    IMAGE_EXTENSIONS,
    copy_to_clipboard,
    list_images_in_dir,
    open_folder_in_explorer,
    send_telegram_message,
    send_windows_toast,
)
from app.services.policy_guard import check_post_safety
from app.services.scheduler_engine import (
    generate_smart_schedule,
    get_recent_caption_hashes,
    run_due_notifications_once,
)
from app.services.spintax import compute_caption_hash, render_laptop_caption

STATIC_DIR = Path(__file__).resolve().parent / "static"

_SCHEDULE_JOIN_SELECT = """
    SELECT sq.*,
           l.sku AS laptop_sku, l.name AS laptop_name, l.price_vnd AS laptop_price,
           l.image_dir AS image_dir, l.status AS laptop_status,
           g.name AS group_name, g.url AS group_url, g.category AS group_category, g.notes AS group_notes,
           t.name AS template_name
    FROM schedule_queue sq
    JOIN laptops l ON l.id = sq.laptop_id
    JOIN groups g ON g.id = sq.group_id
    LEFT JOIN templates t ON t.id = sq.template_id
"""


_CLOUD_TELEGRAM_ACTIVE: bool | None = None


async def _reminder_loop(stop_event: asyncio.Event) -> None:
    """Background loop checking for due scheduled posts without keeping Neon awake unnecessarily."""
    cloud = _is_cloud_runtime()
    interval = 60.0 if cloud else 20.0
    while not stop_event.is_set():
        should_run = True
        if cloud and _CLOUD_TELEGRAM_ACTIVE is False:
            should_run = False
        if should_run:
            try:
                await asyncio.to_thread(run_due_notifications_once)
            except Exception:
                pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize schema, warm secret cache, and run background reminder loop."""
    global _CLOUD_TELEGRAM_ACTIVE
    init_db()
    with get_db() as conn:
        get_or_create_secret_key(conn)
        settings = load_settings(conn)
        _CLOUD_TELEGRAM_ACTIVE = settings.get("telegram_enabled", "0") == "1"

    stop_event = asyncio.Event()
    task = asyncio.create_task(_reminder_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        close_pools()


app = FastAPI(
    title="Laptop Group Assistant",
    description="Trợ lý chuẩn bị nội dung và nhắc lịch đăng hội nhóm Facebook bán laptop (bán tự động, an toàn tài khoản).",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_PUBLIC_API_PATHS = {
    "/api/health",
    "/api/auth/status",
    "/api/auth/login",
    "/api/auth/register",
    "/api/auth/logout",
}


def _is_cloud_runtime() -> bool:
    return bool(os.environ.get("RENDER") or os.environ.get("CLOUD_MODE") or sys.platform != "win32")


def _cookie_secure(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    return proto == "https"


def _set_session_cookie(response: Response, token: str, request: Request) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        max_age=30 * 86400,
        path="/",
    )


def _authenticate_from_token_sync(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    secret = get_or_create_secret_key(None)
    if not secret:
        with get_db() as conn:
            secret = get_or_create_secret_key(conn)
    payload = verify_session_token(token, secret)
    if not payload:
        return None

    uid = int(payload["uid"])
    cached = get_cached_user(uid)
    if cached is not None:
        return cached

    with get_db() as conn:
        row = conn.execute(
            "SELECT id, username, display_name, created_at FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
    if row is None:
        return None
    user_dict = dict(row)
    set_cached_user(user_dict)
    return user_dict


def _get_authenticated_user(conn: Any, request: Request) -> dict[str, Any] | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    secret = get_or_create_secret_key(conn)
    payload = verify_session_token(token, secret)
    if not payload:
        return None
    uid = int(payload["uid"])
    cached = get_cached_user(uid)
    if cached is not None:
        return cached
    row = conn.execute(
        "SELECT id, username, display_name, created_at FROM users WHERE id = ?",
        (uid,),
    ).fetchone()
    if row is None:
        return None
    user_dict = dict(row)
    set_cached_user(user_dict)
    return user_dict


@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in _PUBLIC_API_PATHS:
        token = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            return JSONResponse(status_code=401, content={"detail": "Chưa đăng nhập."})
        secret = get_or_create_secret_key(None)
        if secret:
            payload = verify_session_token(token, secret)
            if not payload:
                return JSONResponse(status_code=401, content={"detail": "Chưa đăng nhập."})
            cached = get_cached_user(int(payload["uid"]))
            if cached is not None:
                request.state.user = cached
                return await call_next(request)
        user = await asyncio.to_thread(_authenticate_from_token_sync, token)
        if user is None:
            return JSONResponse(status_code=401, content={"detail": "Chưa đăng nhập."})
        request.state.user = user
    return await call_next(request)


def _row_to_dict(row: Any) -> dict[str, Any]:
    return dict(row) if row is not None else {}


def _list_cloud_photos(
    conn: Any,
    laptop_id: int | None = None,
    batch_key: str | None = None,
) -> list[dict[str, Any]]:
    if laptop_id is not None:
        rows = conn.execute(
            "SELECT id, filename, content_type, size_bytes, created_at FROM laptop_photos WHERE laptop_id = ? ORDER BY id ASC",
            (laptop_id,),
        ).fetchall()
    elif batch_key:
        rows = conn.execute(
            "SELECT id, filename, content_type, size_bytes, created_at FROM laptop_photos WHERE batch_key = ? ORDER BY id ASC",
            (batch_key,),
        ).fetchall()
    else:
        return []

    return [
        {
            "id": r["id"],
            "filename": r["filename"],
            "content_type": r["content_type"],
            "size_bytes": r["size_bytes"],
            "url": f"/api/photos/{r['id']}",
        }
        for r in rows
    ]


def _get_laptop_or_404(conn: Any, laptop_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM laptops WHERE id = ?", (laptop_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy laptop.")
    return dict(row)


def _get_group_or_404(conn: Any, group_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội nhóm.")
    return dict(row)


def _get_template_or_default(conn: Any, template_id: int | None) -> dict[str, Any]:
    if template_id is not None:
        row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if row is not None:
            return dict(row)
    row = conn.execute("SELECT * FROM templates WHERE is_active = 1 ORDER BY id ASC LIMIT 1").fetchone()
    if row is None:
        raise HTTPException(status_code=400, detail="Chưa có mẫu nội dung nào trong hệ thống.")
    return dict(row)


def _enrich_schedule_rows_batch(conn: Any, rows: list[Any]) -> list[dict[str, Any]]:
    """Enrich schedule rows with warnings, local filenames, and batch-loaded cloud photos."""
    items = [dict(r) for r in rows]
    if not items:
        return []

    laptop_ids = sorted({int(item["laptop_id"]) for item in items})
    photos_by_laptop: dict[int, list[dict[str, Any]]] = {lid: [] for lid in laptop_ids}
    placeholders = ",".join("?" for _ in laptop_ids)
    photo_rows = conn.execute(
        f"SELECT id, laptop_id, filename, content_type, size_bytes FROM laptop_photos "
        f"WHERE laptop_id IN ({placeholders}) ORDER BY id ASC",
        laptop_ids,
    ).fetchall()
    for pr in photo_rows:
        lid = int(pr["laptop_id"])
        photos_by_laptop.setdefault(lid, []).append(
            {
                "id": pr["id"],
                "filename": pr["filename"],
                "content_type": pr["content_type"],
                "size_bytes": pr["size_bytes"],
                "url": f"/api/photos/{pr['id']}",
            }
        )

    for item in items:
        try:
            item["warnings"] = json.loads(item.get("warnings_json") or "[]")
        except json.JSONDecodeError:
            item["warnings"] = []
        item["images"] = list_images_in_dir(item.get("image_dir") or "")
        item["cloud_photos"] = photos_by_laptop.get(int(item["laptop_id"]), [])
    return items


def _enrich_schedule_row(conn: Any, row: Any) -> dict[str, Any]:
    return _enrich_schedule_rows_batch(conn, [row])[0]


@app.get("/", include_in_schema=False)
def serve_index():
    """Serve the warm-cream single-page UI."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI chưa được khởi tạo.")
    return FileResponse(str(index_path))


# ---------------------------------------------------------------------------
# Health & Authentication
# ---------------------------------------------------------------------------

def _run_readonly(fn):
    """Run a read-only DB callback in autocommit mode, retrying once if a pooled PG socket dropped."""
    for attempt in range(2):
        try:
            with get_db(readonly=True) as conn:
                return fn(conn)
        except Exception as exc:
            if attempt == 0 and is_transient_pg_error(exc):
                continue
            raise


def _get_cached_user_from_request(request: Request) -> dict[str, Any] | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    secret = get_or_create_secret_key(None)
    if not secret:
        return None
    payload = verify_session_token(token, secret)
    if not payload:
        return None
    return get_cached_user(int(payload["uid"]))


@app.get("/api/health")
def healthcheck():
    """Lightweight health endpoint for Render."""
    _run_readonly(lambda conn: conn.execute("SELECT 1").fetchone())
    return {
        "status": "ok",
        "db": "postgres" if is_postgres_mode() else "sqlite",
        "cloud_runtime": _is_cloud_runtime(),
    }


@app.get("/api/auth/status")
def auth_status(request: Request, bootstrap: int = Query(default=0)):
    """Return authentication state and optionally full bootstrap payload in 1 DB round-trip."""
    cached_user = _get_cached_user_from_request(request)

    def _work(conn: Any) -> dict[str, Any]:
        user = cached_user if cached_user is not None else _get_authenticated_user(conn, request)
        if bootstrap and user is not None:
            boot_data, total_users = _build_bootstrap_payload(conn, include_user_count=True)
            settings = boot_data["settings"]
        else:
            batches = execute_batch_selects(
                conn,
                [
                    "SELECT COUNT(*) AS cnt FROM users",
                    "SELECT key, value FROM settings",
                ],
            )
            total_users = int(batches[0][0]["cnt"]) if batches[0] else 0
            settings = dict(DEFAULT_SETTINGS)
            for row in batches[1]:
                settings[row["key"]] = row["value"]
            boot_data = None

        has_users = total_users > 0
        registration_open = (not has_users) or (settings.get("allow_registration", "0") == "1")
        result = {
            "authenticated": user is not None,
            "user": user,
            "has_users": has_users,
            "registration_open": registration_open,
            "is_cloud": _is_cloud_runtime() or is_postgres_mode(),
            "cloud_runtime": _is_cloud_runtime(),
        }
        if boot_data is not None:
            result["bootstrap"] = boot_data
        return result

    return _run_readonly(_work)


@app.post("/api/auth/register", status_code=201)
def auth_register(payload: AuthCredentials, request: Request, response: Response):
    """Register the initial owner account (or a new user if unlocked by owner)."""
    username = payload.username.strip().lower()
    if not USERNAME_RE.match(username):
        raise HTTPException(
            status_code=400,
            detail="Tên đăng nhập dài 3-40 ký tự, chỉ gồm chữ, số, dấu chấm, gạch dưới hoặc gạch ngang.",
        )

    with get_db() as conn:
        total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        settings = load_settings(conn)
        current_user = _get_authenticated_user(conn, request)
        if total_users > 0 and settings.get("allow_registration", "0") != "1" and current_user is None:
            raise HTTPException(
                status_code=403,
                detail="Đăng ký đã khóa vì hệ thống chỉ dành cho chủ sở hữu.",
            )

        existing = conn.execute(
            "SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
        if existing is not None:
            raise HTTPException(status_code=400, detail="Tên đăng nhập này đã tồn tại.")

        display = payload.display_name.strip() or payload.username.strip()
        pw_hash = hash_password(payload.password)
        ts = now_iso()
        cur = conn.execute(
            "INSERT INTO users (username, display_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (username, display, pw_hash, ts),
        )
        user_id = cur.lastrowid
        secret = get_or_create_secret_key(conn)
        token = create_session_token(user_id, username, secret)
        user_info = {"id": user_id, "username": username, "display_name": display, "created_at": ts}

    set_cached_user(user_info)
    _set_session_cookie(response, token, request)
    return {
        "authenticated": True,
        "user": user_info,
    }


@app.post("/api/auth/login")
def auth_login(payload: LoginCredentials, request: Request, response: Response):
    """Authenticate an existing user and set signed HttpOnly session cookie."""
    username = payload.username.strip().lower()
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
        if row is None or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu.")
        secret = get_or_create_secret_key(conn)
        token = create_session_token(row["id"], row["username"], secret)
        user_info = {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "created_at": row["created_at"],
        }

    set_cached_user(user_info)
    _set_session_cookie(response, token, request)
    return {"authenticated": True, "user": user_info}


@app.post("/api/auth/logout")
def auth_logout(response: Response):
    """Clear active session cookie."""
    invalidate_user_cache()
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@app.post("/api/auth/change-password")
def auth_change_password(payload: ChangePasswordRequest, request: Request):
    """Change password for the currently logged-in user."""
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập.")
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if row is None or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng.")
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), user["id"]),
        )
    invalidate_user_cache(user["id"])
    return {"ok": True, "message": "Đã đổi mật khẩu thành công."}


# ---------------------------------------------------------------------------
# Query Helpers & Bootstrap (Single-Connection Fast Load)
# ---------------------------------------------------------------------------

def _query_dashboard(conn: Any, settings: dict[str, str] | None = None) -> dict[str, Any]:
    settings = settings or load_settings(conn)
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    now_str = now.strftime("%Y-%m-%dT%H:%M")

    posted_today = conn.execute(
        "SELECT COUNT(*) FROM post_logs WHERE substr(logged_at, 1, 10) = ? AND outcome IN ('posted', 'awaiting_approval')",
        (today_str,),
    ).fetchone()[0]
    available_laptops = conn.execute(
        "SELECT COUNT(*) FROM laptops WHERE status = 'available'"
    ).fetchone()[0]
    total_laptops = conn.execute("SELECT COUNT(*) FROM laptops").fetchone()[0]
    active_groups = conn.execute("SELECT COUNT(*) FROM groups WHERE is_active = 1").fetchone()[0]
    pending_count = conn.execute(
        "SELECT COUNT(*) FROM schedule_queue WHERE status IN ('pending', 'prepared')"
    ).fetchone()[0]

    queue_sql = _SCHEDULE_JOIN_SELECT + """
        WHERE sq.status IN ('pending', 'prepared')
        ORDER BY sq.scheduled_at ASC
    """
    all_pending = _enrich_schedule_rows_batch(conn, conn.execute(queue_sql).fetchall())
    due_now = [item for item in all_pending if item["scheduled_at"] <= now_str]
    upcoming = [item for item in all_pending if item["scheduled_at"] > now_str]

    recent_logs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT pl.*, l.sku AS laptop_sku, l.name AS laptop_name, g.name AS group_name, g.url AS group_url
            FROM post_logs pl
            LEFT JOIN laptops l ON l.id = pl.laptop_id
            LEFT JOIN groups g ON g.id = pl.group_id
            ORDER BY pl.logged_at DESC LIMIT 12
            """
        ).fetchall()
    ]

    return {
        "posted_today": posted_today,
        "daily_limit": int(settings.get("daily_post_limit") or 8),
        "min_interval_minutes": int(settings.get("min_interval_minutes") or 12),
        "available_laptops": available_laptops,
        "total_laptops": total_laptops,
        "active_groups": active_groups,
        "pending_count": pending_count,
        "due_now": due_now,
        "upcoming": upcoming,
        "recent_logs": recent_logs,
        "sound_alert_enabled": settings.get("sound_alert_enabled", "1") == "1",
        "cloud_runtime": _is_cloud_runtime(),
        "is_postgres": is_postgres_mode(),
        "server_time": now_str,
    }


def _query_laptops(conn: Any, status: str | None = None) -> list[dict[str, Any]]:
    if status:
        rows = conn.execute(
            "SELECT * FROM laptops WHERE status = ? ORDER BY updated_at DESC, id DESC",
            (status,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM laptops ORDER BY updated_at DESC, id DESC").fetchall()

    if not rows:
        return []

    photos_map: dict[int, list[dict[str, Any]]] = {}
    for pr in conn.execute(
        "SELECT id, laptop_id, filename, content_type, size_bytes FROM laptop_photos WHERE laptop_id IS NOT NULL ORDER BY id ASC"
    ).fetchall():
        lid = int(pr["laptop_id"])
        photos_map.setdefault(lid, []).append(
            {
                "id": pr["id"],
                "filename": pr["filename"],
                "content_type": pr["content_type"],
                "size_bytes": pr["size_bytes"],
                "url": f"/api/photos/{pr['id']}",
            }
        )

    counts_map: dict[int, int] = {}
    for cr in conn.execute(
        "SELECT laptop_id, COUNT(*) AS cnt FROM post_logs "
        "WHERE outcome IN ('posted', 'awaiting_approval') GROUP BY laptop_id"
    ).fetchall():
        counts_map[int(cr["laptop_id"])] = int(cr["cnt"])

    items = []
    for row in rows:
        item = dict(row)
        imgs = list_images_in_dir(item.get("image_dir") or "")
        cloud_photos = photos_map.get(int(item["id"]), [])
        item["images"] = imgs
        item["cloud_photos"] = cloud_photos
        item["image_count"] = len({p["filename"] for p in cloud_photos} | set(imgs))
        item["posted_count"] = counts_map.get(int(item["id"]), 0)
        items.append(item)
    return items


def _query_groups(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM groups ORDER BY is_active DESC, name ASC").fetchall()
    if not rows:
        return []

    last_map: dict[int, str] = {}
    for lr in conn.execute(
        "SELECT group_id, MAX(logged_at) AS last_logged_at FROM post_logs "
        "WHERE outcome IN ('posted', 'awaiting_approval') GROUP BY group_id"
    ).fetchall():
        if lr["last_logged_at"]:
            last_map[int(lr["group_id"])] = str(lr["last_logged_at"])

    now = datetime.now()
    items = []
    for row in rows:
        item = dict(row)
        last_ts = last_map.get(int(item["id"]))
        item["last_posted_at"] = last_ts
        item["cooldown_remaining_hours"] = 0.0
        if last_ts:
            try:
                last_dt = datetime.strptime(last_ts[:19], "%Y-%m-%dT%H:%M:%S")
                elapsed_h = (now - last_dt).total_seconds() / 3600.0
                remain = max(0.0, float(item["cooldown_hours"]) - elapsed_h)
                item["cooldown_remaining_hours"] = round(remain, 1)
            except ValueError:
                pass
        item["requires_approval"] = bool(item["requires_approval"])
        item["allow_price"] = bool(item["allow_price"])
        item["allow_phone_link"] = bool(item["allow_phone_link"])
        item["is_active"] = bool(item["is_active"])
        items.append(item)
    return items


def _query_templates(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM templates ORDER BY is_active DESC, id ASC").fetchall()
    result = []
    for row in rows:
        d = dict(row)
        d["is_active"] = bool(d["is_active"])
        result.append(d)
    return result


def _query_schedule(conn: Any, status: str | None = None) -> list[dict[str, Any]]:
    sql = _SCHEDULE_JOIN_SELECT
    params: list[Any] = []
    if status and status != "all":
        sql += " WHERE sq.status = ?"
        params.append(status)
    sql += " ORDER BY sq.scheduled_at ASC, sq.id ASC"
    rows = conn.execute(sql, params).fetchall()
    return _enrich_schedule_rows_batch(conn, rows)


def _query_history(conn: Any, limit: int = 100) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT pl.*,
               l.sku AS laptop_sku, l.name AS laptop_name, l.price_vnd AS laptop_price,
               g.name AS group_name, g.url AS group_url,
               t.name AS template_name
        FROM post_logs pl
        LEFT JOIN laptops l ON l.id = pl.laptop_id
        LEFT JOIN groups g ON g.id = pl.group_id
        LEFT JOIN templates t ON t.id = pl.template_id
        ORDER BY pl.logged_at DESC, pl.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def _query_settings(conn: Any) -> dict[str, str]:
    data = load_settings(conn)
    data.pop("auth_secret_key", None)
    return data


def _build_bootstrap_payload(
    conn: Any,
    include_user_count: bool = False,
) -> tuple[dict[str, Any], int]:
    """Load all workspace data in 1 batch round-trip on PostgreSQL (or 10 small reads on SQLite)."""
    queries = [
        "SELECT key, value FROM settings",
        "SELECT * FROM laptops ORDER BY updated_at DESC, id DESC",
        "SELECT id, laptop_id, filename, content_type, size_bytes FROM laptop_photos WHERE laptop_id IS NOT NULL ORDER BY id ASC",
        "SELECT * FROM groups ORDER BY is_active DESC, name ASC",
        "SELECT * FROM templates ORDER BY is_active DESC, id ASC",
        "SELECT * FROM schedule_queue ORDER BY scheduled_at ASC, id ASC",
        "SELECT laptop_id, COUNT(*) AS cnt FROM post_logs WHERE outcome IN ('posted', 'awaiting_approval') GROUP BY laptop_id",
        "SELECT group_id, MAX(logged_at) AS last_logged_at FROM post_logs WHERE outcome IN ('posted', 'awaiting_approval') GROUP BY group_id",
        "SELECT substr(logged_at, 1, 10) AS day, COUNT(*) AS cnt FROM post_logs WHERE outcome IN ('posted', 'awaiting_approval') GROUP BY substr(logged_at, 1, 10) ORDER BY day DESC LIMIT 14",
        "SELECT * FROM post_logs ORDER BY logged_at DESC, id DESC LIMIT 80",
    ]
    if include_user_count:
        queries.append("SELECT COUNT(*) AS cnt FROM users")

    batches = execute_batch_selects(conn, queries)
    (
        settings_rows,
        laptop_rows,
        photo_rows,
        group_rows,
        template_rows,
        schedule_rows,
        laptop_count_rows,
        group_last_rows,
        day_count_rows,
        history_rows,
    ) = batches[:10]
    total_users = int(batches[10][0]["cnt"]) if include_user_count and batches[10] else 0

    settings = dict(DEFAULT_SETTINGS)
    for row in settings_rows:
        settings[row["key"]] = row["value"]
    settings.pop("auth_secret_key", None)

    photos_map: dict[int, list[dict[str, Any]]] = {}
    for pr in photo_rows:
        lid = int(pr["laptop_id"])
        photos_map.setdefault(lid, []).append(
            {
                "id": pr["id"],
                "filename": pr["filename"],
                "content_type": pr["content_type"],
                "size_bytes": pr["size_bytes"],
                "url": f"/api/photos/{pr['id']}",
            }
        )

    laptop_counts = {int(r["laptop_id"]): int(r["cnt"]) for r in laptop_count_rows}
    laptops: list[dict[str, Any]] = []
    laptops_by_id: dict[int, dict[str, Any]] = {}
    for row in laptop_rows:
        item = dict(row)
        lid = int(item["id"])
        imgs = list_images_in_dir(item.get("image_dir") or "")
        cloud_photos = photos_map.get(lid, [])
        item["images"] = imgs
        item["cloud_photos"] = cloud_photos
        item["image_count"] = len({p["filename"] for p in cloud_photos} | set(imgs))
        item["posted_count"] = laptop_counts.get(lid, 0)
        laptops.append(item)
        laptops_by_id[lid] = item

    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    now_str = now.strftime("%Y-%m-%dT%H:%M")

    group_last_map = {
        int(r["group_id"]): str(r["last_logged_at"])
        for r in group_last_rows
        if r["last_logged_at"]
    }
    groups: list[dict[str, Any]] = []
    groups_by_id: dict[int, dict[str, Any]] = {}
    for row in group_rows:
        item = dict(row)
        gid = int(item["id"])
        last_ts = group_last_map.get(gid)
        item["last_posted_at"] = last_ts
        item["cooldown_remaining_hours"] = 0.0
        if last_ts:
            try:
                last_dt = datetime.strptime(last_ts[:19], "%Y-%m-%dT%H:%M:%S")
                elapsed_h = (now - last_dt).total_seconds() / 3600.0
                remain = max(0.0, float(item["cooldown_hours"]) - elapsed_h)
                item["cooldown_remaining_hours"] = round(remain, 1)
            except ValueError:
                pass
        item["requires_approval"] = bool(item["requires_approval"])
        item["allow_price"] = bool(item["allow_price"])
        item["allow_phone_link"] = bool(item["allow_phone_link"])
        item["is_active"] = bool(item["is_active"])
        groups.append(item)
        groups_by_id[gid] = item

    templates: list[dict[str, Any]] = []
    templates_by_id: dict[int, dict[str, Any]] = {}
    for row in template_rows:
        d = dict(row)
        d["is_active"] = bool(d["is_active"])
        templates.append(d)
        templates_by_id[int(d["id"])] = d

    schedule: list[dict[str, Any]] = []
    for row in schedule_rows:
        lid = int(row["laptop_id"])
        gid = int(row["group_id"])
        laptop = laptops_by_id.get(lid)
        group = groups_by_id.get(gid)
        if laptop is None or group is None:
            continue
        tpl_id = row.get("template_id")
        tpl = templates_by_id.get(int(tpl_id)) if tpl_id is not None else None
        item = dict(row)
        item["laptop_sku"] = laptop.get("sku", "")
        item["laptop_name"] = laptop["name"]
        item["laptop_price"] = laptop["price_vnd"]
        item["image_dir"] = laptop.get("image_dir") or ""
        item["laptop_status"] = laptop["status"]
        item["group_name"] = group["name"]
        item["group_url"] = group["url"]
        item["group_category"] = group.get("category") or ""
        item["group_notes"] = group.get("notes") or ""
        item["template_name"] = tpl["name"] if tpl else None
        try:
            item["warnings"] = json.loads(item.get("warnings_json") or "[]")
        except json.JSONDecodeError:
            item["warnings"] = []
        item["images"] = laptop["images"]
        item["cloud_photos"] = laptop["cloud_photos"]
        schedule.append(item)

    history: list[dict[str, Any]] = []
    for row in history_rows:
        laptop = laptops_by_id.get(int(row["laptop_id"]))
        group = groups_by_id.get(int(row["group_id"]))
        tpl_id = row.get("template_id")
        tpl = templates_by_id.get(int(tpl_id)) if tpl_id is not None else None
        item = dict(row)
        item["laptop_sku"] = laptop.get("sku") if laptop else None
        item["laptop_name"] = laptop.get("name") if laptop else None
        item["laptop_price"] = laptop.get("price_vnd") if laptop else None
        item["group_name"] = group.get("name") if group else None
        item["group_url"] = group.get("url") if group else None
        item["template_name"] = tpl.get("name") if tpl else None
        history.append(item)

    day_counts = {str(r["day"]): int(r["cnt"]) for r in day_count_rows if r["day"]}
    all_pending = [item for item in schedule if item["status"] in ("pending", "prepared")]
    due_now = [item for item in all_pending if item["scheduled_at"] <= now_str]
    upcoming = [item for item in all_pending if item["scheduled_at"] > now_str]

    dashboard = {
        "posted_today": day_counts.get(today_str, 0),
        "daily_limit": int(settings.get("daily_post_limit") or 8),
        "min_interval_minutes": int(settings.get("min_interval_minutes") or 12),
        "available_laptops": sum(1 for l in laptops if l["status"] == "available"),
        "total_laptops": len(laptops),
        "active_groups": sum(1 for g in groups if g["is_active"]),
        "pending_count": len(all_pending),
        "due_now": due_now,
        "upcoming": upcoming,
        "recent_logs": history[:12],
        "sound_alert_enabled": settings.get("sound_alert_enabled", "1") == "1",
        "cloud_runtime": _is_cloud_runtime(),
        "is_postgres": is_postgres_mode(),
        "server_time": now_str,
    }

    return (
        {
            "dashboard": dashboard,
            "laptops": laptops,
            "groups": groups,
            "templates": templates,
            "schedule": schedule,
            "history": history,
            "settings": settings,
        },
        total_users,
    )


@app.get("/api/bootstrap")
def get_bootstrap():
    """Fetch all workspace data in one HTTP call and 1 PostgreSQL batch round-trip."""
    return _run_readonly(lambda conn: _build_bootstrap_payload(conn)[0])


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.get("/api/dashboard")
def get_dashboard():
    """Return summary metrics, due reminders, upcoming queue, and recent history."""
    return _run_readonly(lambda conn: _query_dashboard(conn))


# ---------------------------------------------------------------------------
# Laptops Inventory
# ---------------------------------------------------------------------------

@app.get("/api/laptops")
def list_laptops(status: Optional[str] = Query(default=None)):
    """List all laptops with image count and post count."""
    return _run_readonly(lambda conn: _query_laptops(conn, status=status))


@app.get("/api/laptops/next-sku")
def get_next_laptop_sku():
    """Suggest the next unique SKU code for adding a new laptop."""
    return _run_readonly(lambda conn: {"next_sku": generate_next_sku(conn)})


@app.post("/api/laptops", status_code=201)
def create_laptop(payload: LaptopCreate):
    """Create a new laptop inventory entry with a unique SKU."""
    ts = now_iso()
    with get_db() as conn:
        sku = payload.sku.strip().upper()
        if not sku:
            sku = generate_next_sku(conn)
        else:
            clash = conn.execute(
                "SELECT id FROM laptops WHERE LOWER(sku) = LOWER(?)", (sku,)
            ).fetchone()
            if clash is not None:
                if payload.auto_sku:
                    sku = generate_next_sku(conn)
                else:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Mã máy '{sku}' đã tồn tại. Vui lòng chọn mã khác hoặc để trống để tự sinh.",
                    )

        cur = conn.execute(
            """
            INSERT INTO laptops (
                sku, name, brand, cpu, ram, storage, gpu, screen, condition_text,
                price_vnd, warranty, location, contact_note, image_dir, highlights,
                status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sku,
                payload.name.strip(),
                payload.brand.strip(),
                payload.cpu.strip(),
                payload.ram.strip(),
                payload.storage.strip(),
                payload.gpu.strip(),
                payload.screen.strip(),
                payload.condition_text.strip(),
                payload.price_vnd,
                payload.warranty.strip(),
                payload.location.strip(),
                payload.contact_note.strip(),
                payload.image_dir.strip(),
                payload.highlights.strip(),
                payload.status,
                ts,
                ts,
            ),
        )
        new_id = cur.lastrowid
        if payload.photo_batch_key.strip():
            conn.execute(
                "UPDATE laptop_photos SET laptop_id = ?, batch_key = '' WHERE batch_key = ?",
                (new_id, payload.photo_batch_key.strip()),
            )
        return _row_to_dict(conn.execute("SELECT * FROM laptops WHERE id = ?", (new_id,)).fetchone())


@app.put("/api/laptops/{laptop_id}")
def update_laptop(laptop_id: int, payload: LaptopUpdate):
    """Update laptop fields or status (`available`/`deposited`/`sold`)."""
    with get_db() as conn:
        existing = _get_laptop_or_404(conn, laptop_id)
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return existing
        for key, val in updates.items():
            if isinstance(val, str):
                updates[key] = val.strip()

        if "sku" in updates:
            sku = updates["sku"].upper()
            if not sku:
                sku = generate_next_sku(conn)
            else:
                clash = conn.execute(
                    "SELECT id FROM laptops WHERE LOWER(sku) = LOWER(?) AND id != ?",
                    (sku, laptop_id),
                ).fetchone()
                if clash is not None:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Mã máy '{sku}' đã thuộc về máy khác.",
                    )
            updates["sku"] = sku

        updates["updated_at"] = now_iso()

        set_clause = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [laptop_id]
        conn.execute(f"UPDATE laptops SET {set_clause} WHERE id = ?", params)

        # If laptop marked sold, mark pending items skipped to prevent accidental posting
        if updates.get("status") == "sold":
            conn.execute(
                "UPDATE schedule_queue SET status = 'skipped' WHERE laptop_id = ? AND status = 'pending'",
                (laptop_id,),
            )

        return _get_laptop_or_404(conn, laptop_id)


@app.delete("/api/laptops/{laptop_id}")
def delete_laptop(laptop_id: int):
    """Delete a laptop from inventory."""
    with get_db() as conn:
        _get_laptop_or_404(conn, laptop_id)
        conn.execute("DELETE FROM laptops WHERE id = ?", (laptop_id,))
        return {"deleted": True, "id": laptop_id}


@app.get("/api/laptops/{laptop_id}/images")
def get_laptop_images(laptop_id: int):
    """List image files in the laptop's configured folder."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, laptop_id)
        images = list_images_in_dir(laptop.get("image_dir") or "")
        return {"image_dir": laptop.get("image_dir") or "", "images": images}


@app.get("/api/laptops/{laptop_id}/images/{filename}")
def serve_laptop_image(laptop_id: int, filename: str):
    """Serve an image thumbnail safely from the laptop's configured image_dir."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, laptop_id)
    folder = (laptop.get("image_dir") or "").strip()
    if not folder:
        raise HTTPException(status_code=404, detail="Chưa có thư mục ảnh.")
    base_dir = Path(folder).resolve()
    target = (base_dir / filename).resolve()
    if target.parent != base_dir or target.suffix.lower() not in IMAGE_EXTENSIONS or not target.is_file():
        raise HTTPException(status_code=404, detail="Ảnh không tồn tại.")
    return FileResponse(str(target))


@app.post("/api/laptops/{laptop_id}/open-folder")
def open_laptop_folder(laptop_id: int):
    """Open the laptop's photo folder in Windows Explorer."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, laptop_id)
    ok, msg = open_folder_in_explorer(laptop.get("image_dir") or "")
    return {"ok": ok, "message": msg}


# ---------------------------------------------------------------------------
# Facebook Groups
# ---------------------------------------------------------------------------

@app.get("/api/groups")
def list_groups():
    """List Facebook groups enriched with cooldown status."""
    return _run_readonly(lambda conn: _query_groups(conn))


@app.post("/api/groups", status_code=201)
def create_group(payload: GroupCreate):
    """Add a target Facebook Group and its posting rules."""
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO groups (
                name, url, category, requires_approval, allow_price,
                allow_phone_link, cooldown_hours, banned_keywords, notes, is_active, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.url.strip(),
                payload.category.strip(),
                int(payload.requires_approval),
                int(payload.allow_price),
                int(payload.allow_phone_link),
                payload.cooldown_hours,
                payload.banned_keywords.strip(),
                payload.notes.strip(),
                int(payload.is_active),
                now_iso(),
            ),
        )
        return _row_to_dict(conn.execute("SELECT * FROM groups WHERE id = ?", (cur.lastrowid,)).fetchone())


@app.put("/api/groups/{group_id}")
def update_group(group_id: int, payload: GroupUpdate):
    """Update a Facebook Group's metadata or safety rules."""
    with get_db() as conn:
        existing = _get_group_or_404(conn, group_id)
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return existing
        for key, val in list(updates.items()):
            if isinstance(val, bool):
                updates[key] = int(val)
            elif isinstance(val, str):
                updates[key] = val.strip()
        set_clause = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [group_id]
        conn.execute(f"UPDATE groups SET {set_clause} WHERE id = ?", params)
        return _get_group_or_404(conn, group_id)


@app.delete("/api/groups/{group_id}")
def delete_group(group_id: int):
    """Delete a Facebook Group."""
    with get_db() as conn:
        _get_group_or_404(conn, group_id)
        conn.execute("DELETE FROM groups WHERE id = ?", (group_id,))
        return {"deleted": True, "id": group_id}


# ---------------------------------------------------------------------------
# Templates & Content Engine
# ---------------------------------------------------------------------------

@app.get("/api/templates")
def list_templates():
    """List post caption templates."""
    return _run_readonly(lambda conn: _query_templates(conn))


@app.post("/api/templates", status_code=201)
def create_template(payload: TemplateCreate):
    """Create a new Spintax laptop post template."""
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO templates (name, style, body, is_active, created_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), payload.style.strip(), payload.body.strip(), int(payload.is_active), now_iso()),
        )
        return _row_to_dict(conn.execute("SELECT * FROM templates WHERE id = ?", (cur.lastrowid,)).fetchone())


@app.put("/api/templates/{template_id}")
def update_template(template_id: int, payload: TemplateUpdate):
    """Edit an existing template."""
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy mẫu nội dung.")
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return dict(existing)
        for key, val in list(updates.items()):
            if isinstance(val, bool):
                updates[key] = int(val)
            elif isinstance(val, str):
                updates[key] = val.strip()
        set_clause = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [template_id]
        conn.execute(f"UPDATE templates SET {set_clause} WHERE id = ?", params)
        return _row_to_dict(conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone())


@app.delete("/api/templates/{template_id}")
def delete_template(template_id: int):
    """Delete a template."""
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy mẫu nội dung.")
        conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))
        return {"deleted": True, "id": template_id}


@app.post("/api/render-preview")
def render_preview(payload: RenderPreviewRequest):
    """Generate or inspect a post caption and run Policy Guard warnings."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, payload.laptop_id)
        group = _get_group_or_404(conn, payload.group_id) if payload.group_id else None

        if payload.custom_caption is not None:
            caption = payload.custom_caption.strip()
            cap_hash = compute_caption_hash(caption)
        else:
            template = _get_template_or_default(conn, payload.template_id)
            existing_hashes = get_recent_caption_hashes(conn)
            caption, cap_hash = render_laptop_caption(
                template["body"],
                laptop,
                existing_hashes=existing_hashes,
            )

        warnings = check_post_safety(
            conn,
            laptop=laptop,
            group=group,
            caption=caption,
            scheduled_at=payload.scheduled_at,
        )
        return {
            "caption": caption,
            "caption_hash": cap_hash,
            "warnings": warnings,
            "images": list_images_in_dir(laptop.get("image_dir") or ""),
            "cloud_photos": _list_cloud_photos(conn, laptop_id=laptop["id"]),
        }


# ---------------------------------------------------------------------------
# Schedule Queue & 1-Click Assistant
# ---------------------------------------------------------------------------

@app.get("/api/schedule")
def list_schedule(status: Optional[str] = Query(default=None)):
    """List scheduled items sorted by scheduled_at."""
    return _run_readonly(lambda conn: _query_schedule(conn, status=status))


@app.post("/api/schedule", status_code=201)
def create_schedule(payload: ScheduleCreate):
    """Queue a single scheduled post and auto-render caption if blank."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, payload.laptop_id)
        group = _get_group_or_404(conn, payload.group_id)
        template = _get_template_or_default(conn, payload.template_id)

        if payload.prepared_caption.strip():
            caption = payload.prepared_caption.strip()
            cap_hash = compute_caption_hash(caption)
        else:
            existing_hashes = get_recent_caption_hashes(conn)
            caption, cap_hash = render_laptop_caption(
                template["body"],
                laptop,
                existing_hashes=existing_hashes,
            )

        warnings = check_post_safety(
            conn,
            laptop=laptop,
            group=group,
            caption=caption,
            scheduled_at=payload.scheduled_at,
        )
        cur = conn.execute(
            """
            INSERT INTO schedule_queue (
                laptop_id, group_id, template_id, scheduled_at,
                prepared_caption, caption_hash, status, notified, warnings_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?)
            """,
            (
                laptop["id"],
                group["id"],
                template["id"],
                payload.scheduled_at.strip(),
                caption,
                cap_hash,
                json.dumps(warnings, ensure_ascii=False),
                now_iso(),
            ),
        )
        row = conn.execute(
            _SCHEDULE_JOIN_SELECT + " WHERE sq.id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return _enrich_schedule_row(conn, row)


@app.post("/api/schedule/smart-generate")
def smart_generate(payload: SmartGenerateRequest):
    """Automatically generate spaced, cooldown-aware schedule items."""
    with get_db() as conn:
        return generate_smart_schedule(conn, payload)


@app.put("/api/schedule/{schedule_id}")
def update_schedule(schedule_id: int, payload: ScheduleUpdate):
    """Update scheduled time, template, caption, or status."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM schedule_queue WHERE id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch đăng.")
        existing = dict(row)
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return _enrich_schedule_row(conn, row)

        if "prepared_caption" in updates and updates["prepared_caption"] is not None:
            updates["prepared_caption"] = updates["prepared_caption"].strip()
            updates["caption_hash"] = compute_caption_hash(updates["prepared_caption"])

        if "scheduled_at" in updates and updates["scheduled_at"] != existing["scheduled_at"]:
            updates["notified"] = 0

        laptop = _get_laptop_or_404(conn, existing["laptop_id"])
        group = _get_group_or_404(conn, existing["group_id"])
        new_caption = updates.get("prepared_caption", existing["prepared_caption"])
        new_time = updates.get("scheduled_at", existing["scheduled_at"])
        warnings = check_post_safety(conn, laptop=laptop, group=group, caption=new_caption, scheduled_at=new_time)
        updates["warnings_json"] = json.dumps(warnings, ensure_ascii=False)

        set_clause = ", ".join(f"{col} = ?" for col in updates)
        params = list(updates.values()) + [schedule_id]
        conn.execute(f"UPDATE schedule_queue SET {set_clause} WHERE id = ?", params)

        updated = conn.execute(
            _SCHEDULE_JOIN_SELECT + " WHERE sq.id = ?",
            (schedule_id,),
        ).fetchone()
        return _enrich_schedule_row(conn, updated)


@app.delete("/api/schedule/{schedule_id}")
def delete_schedule(schedule_id: int):
    """Remove an item from the schedule queue."""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM schedule_queue WHERE id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch đăng.")
        conn.execute("DELETE FROM schedule_queue WHERE id = ?", (schedule_id,))
        return {"deleted": True, "id": schedule_id}


@app.post("/api/schedule/{schedule_id}/spin")
def spin_schedule_caption(schedule_id: int, template_id: Optional[int] = Body(default=None, embed=True)):
    """Regenerate a fresh non-duplicate caption variant for a scheduled item."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM schedule_queue WHERE id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch đăng.")
        item = dict(row)
        laptop = _get_laptop_or_404(conn, item["laptop_id"])
        group = _get_group_or_404(conn, item["group_id"])
        tpl = _get_template_or_default(conn, template_id if template_id is not None else item.get("template_id"))

        existing_hashes = get_recent_caption_hashes(conn)
        if item.get("caption_hash"):
            existing_hashes.add(item["caption_hash"])
        caption, cap_hash = render_laptop_caption(tpl["body"], laptop, existing_hashes=existing_hashes)
        warnings = check_post_safety(conn, laptop=laptop, group=group, caption=caption, scheduled_at=item["scheduled_at"])

        conn.execute(
            """
            UPDATE schedule_queue
            SET template_id = ?, prepared_caption = ?, caption_hash = ?, warnings_json = ?
            WHERE id = ?
            """,
            (tpl["id"], caption, cap_hash, json.dumps(warnings, ensure_ascii=False), schedule_id),
        )
        return {"id": schedule_id, "template_id": tpl["id"], "caption": caption, "caption_hash": cap_hash, "warnings": warnings}


@app.post("/api/schedule/{schedule_id}/prepare")
def prepare_schedule_post(
    schedule_id: int,
    open_explorer: bool = Body(default=True),
    copy_clipboard: bool = Body(default=True),
    caption_override: Optional[str] = Body(default=None),
):
    """1-Click Prepare: copy caption to clipboard, open laptop image folder, and return group URL."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM schedule_queue WHERE id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch đăng.")
        item = dict(row)
        laptop = _get_laptop_or_404(conn, item["laptop_id"])
        group = _get_group_or_404(conn, item["group_id"])

        caption = (caption_override if caption_override is not None else item.get("prepared_caption") or "").strip()
        if not caption:
            tpl = _get_template_or_default(conn, item.get("template_id"))
            caption, cap_hash = render_laptop_caption(
                tpl["body"], laptop, existing_hashes=get_recent_caption_hashes(conn)
            )
        else:
            cap_hash = compute_caption_hash(caption)

        warnings = check_post_safety(conn, laptop=laptop, group=group, caption=caption)
        new_status = item["status"] if item["status"] in ("posted", "awaiting_approval") else "prepared"

        conn.execute(
            """
            UPDATE schedule_queue
            SET prepared_caption = ?, caption_hash = ?, warnings_json = ?, status = ?, notified = 1
            WHERE id = ?
            """,
            (caption, cap_hash, json.dumps(warnings, ensure_ascii=False), new_status, schedule_id),
        )

        cloud_photos = _list_cloud_photos(conn, laptop_id=laptop["id"])

    cloud_mode = _is_cloud_runtime()
    if cloud_mode:
        clip_ok, clip_msg = (False, "Trình duyệt đang copy bài viết...")
        exp_ok, exp_msg = (False, "Đang chạy trên đám mây (tải ảnh trực tiếp ở dưới).")
    else:
        clip_ok, clip_msg = (copy_to_clipboard(caption) if copy_clipboard else (False, "Bỏ qua clipboard."))
        exp_ok, exp_msg = (
            open_folder_in_explorer(laptop.get("image_dir") or "")
            if open_explorer
            else (False, "Bỏ qua mở Explorer.")
        )

    return {
        "id": schedule_id,
        "caption": caption,
        "group_url": group["url"],
        "group_name": group["name"],
        "group_notes": group.get("notes", ""),
        "laptop_sku": laptop.get("sku", ""),
        "laptop_name": laptop["name"],
        "image_dir": laptop.get("image_dir", ""),
        "images": list_images_in_dir(laptop.get("image_dir") or ""),
        "cloud_photos": cloud_photos,
        "warnings": warnings,
        "clipboard_ok": clip_ok,
        "clipboard_message": clip_msg,
        "explorer_ok": exp_ok,
        "explorer_message": exp_msg,
        "cloud_runtime": cloud_mode,
    }


@app.post("/api/schedule/{schedule_id}/complete")
def complete_schedule_post(schedule_id: int, payload: CompletePostRequest):
    """Confirm human posting outcome and log it to post_logs."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM schedule_queue WHERE id = ?", (schedule_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy lịch đăng.")
        item = dict(row)
        caption = (
            payload.caption_override.strip()
            if payload.caption_override is not None
            else (item.get("prepared_caption") or "").strip()
        )
        cap_hash = compute_caption_hash(caption)
        ts = now_iso()

        conn.execute(
            """
            UPDATE schedule_queue
            SET status = ?, prepared_caption = ?, caption_hash = ?, post_url = ?, posted_at = ?, notified = 1
            WHERE id = ?
            """,
            (payload.outcome, caption, cap_hash, payload.post_url.strip(), ts, schedule_id),
        )
        cur = conn.execute(
            """
            INSERT INTO post_logs (
                schedule_id, laptop_id, group_id, template_id,
                caption_snapshot, caption_hash, outcome, post_url, logged_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                schedule_id,
                item["laptop_id"],
                item["group_id"],
                item.get("template_id"),
                caption,
                cap_hash,
                payload.outcome,
                payload.post_url.strip(),
                ts,
            ),
        )
        return {"ok": True, "schedule_id": schedule_id, "log_id": cur.lastrowid, "outcome": payload.outcome}


# ---------------------------------------------------------------------------
# History & Analytics
# ---------------------------------------------------------------------------

@app.get("/api/history")
def list_history(limit: int = Query(default=100, ge=1, le=500)):
    """List posting history with laptop and group names."""
    return _run_readonly(lambda conn: _query_history(conn, limit=limit))


@app.delete("/api/history/{log_id}")
def delete_history_entry(log_id: int):
    """Delete a log entry."""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM post_logs WHERE id = ?", (log_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi lịch sử.")
        conn.execute("DELETE FROM post_logs WHERE id = ?", (log_id,))
        return {"deleted": True, "id": log_id}


# ---------------------------------------------------------------------------
# Settings, Utilities & Demo Seeder
# ---------------------------------------------------------------------------

@app.get("/api/settings")
def get_settings():
    """Fetch safety and notification settings without exposing internal signing secrets."""
    return _run_readonly(lambda conn: _query_settings(conn))


@app.put("/api/settings")
def update_settings(payload: SettingsUpdate):
    """Save safety and notification settings."""
    global _CLOUD_TELEGRAM_ACTIVE
    with get_db() as conn:
        for key, value in payload.values.items():
            if key == "auth_secret_key":
                continue
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
        data = _query_settings(conn)
        _CLOUD_TELEGRAM_ACTIVE = data.get("telegram_enabled", "0") == "1"
        return data


@app.post("/api/settings/test-toast")
def test_windows_toast():
    """Send a test Windows Toast notification."""
    ok = send_windows_toast(
        "Thử nghiệm nhắc lịch đăng laptop",
        "Thông báo Windows đang hoạt động tốt!",
    )
    return {"ok": ok}


@app.post("/api/settings/test-telegram")
def test_telegram():
    """Send a test Telegram message using stored credentials."""
    with get_db() as conn:
        settings = load_settings(conn)
    ok, msg = send_telegram_message(
        settings.get("telegram_bot_token", ""),
        settings.get("telegram_chat_id", ""),
        "💻 Thử nghiệm từ Tool Bán Laptop FB: Kết nối nhắc lịch Telegram thành công!",
    )
    return {"ok": ok, "message": msg}


@app.post("/api/utils/browse-folder")
def browse_local_folder():
    """Open a topmost Windows folder selection dialog with UTF-8 path support."""
    if sys.platform != "win32":
        return {"path": "", "images": [], "cancelled": True, "message": "Chỉ hỗ trợ chọn thư mục trên Windows."}

    tk_script = (
        "import sys, tkinter as tk; from tkinter import filedialog; "
        "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True); "
        "root.update(); "
        "chosen = filedialog.askdirectory(parent=root, title='Chon thu muc chua anh laptop', mustexist=True); "
        "root.destroy(); "
        "sys.stdout.buffer.write((chosen or '').encode('utf-8'))"
    )
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    try:
        res = subprocess.run(
            [sys.executable, "-c", tk_script],
            capture_output=True,
            timeout=120,
            env=env,
        )
        if res.returncode == 0:
            chosen = res.stdout.decode("utf-8", errors="replace").strip()
            if chosen:
                chosen = str(Path(chosen))
            return {
                "path": chosen,
                "images": list_images_in_dir(chosen),
                "cancelled": not bool(chosen),
            }
    except Exception:
        pass

    # Fallback to PowerShell FolderBrowserDialog with a topmost owner form
    ps_cmd = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$owner = New-Object System.Windows.Forms.Form -Property @{TopMost=$true}; "
        "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$f.Description = 'Chon thu muc chua anh laptop'; "
        "if ($f.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $f.SelectedPath }; "
        "$owner.Dispose()"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_cmd],
            capture_output=True,
            timeout=120,
        )
        chosen = res.stdout.decode("utf-8", errors="replace").strip()
        return {
            "path": chosen,
            "images": list_images_in_dir(chosen),
            "cancelled": not bool(chosen),
        }
    except Exception as exc:
        return {"path": "", "images": [], "cancelled": False, "message": str(exc)}


@app.get("/api/utils/folder-images")
def scan_folder_images(path: str = Query(default="")):
    """Scan any local directory path for previewable laptop images."""
    cleaned = (path or "").strip()
    if not cleaned:
        return {"exists": False, "path": "", "images": []}
    p = Path(cleaned)
    exists = p.exists() and p.is_dir()
    return {
        "exists": exists,
        "path": cleaned,
        "images": list_images_in_dir(cleaned) if exists else [],
    }


@app.get("/api/utils/preview-image")
def preview_folder_image(path: str = Query(...), filename: str = Query(...)):
    """Safely serve a preview image from a given local directory before/after saving laptop."""
    cleaned = (path or "").strip()
    if not cleaned:
        raise HTTPException(status_code=404, detail="Thiếu đường dẫn thư mục ảnh.")
    base_dir = Path(cleaned).resolve()
    target = (base_dir / filename).resolve()
    if target.parent != base_dir or target.suffix.lower() not in IMAGE_EXTENSIONS or not target.is_file():
        raise HTTPException(status_code=404, detail="Ảnh không tồn tại.")
    return FileResponse(str(target))


def _slugify_folder_name(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip()).strip("_").lower()
    return slug[:40] or "laptop"


@app.post("/api/laptops/upload-images")
async def upload_laptop_images(
    files: list[UploadFile] = File(...),
    laptop_id: Optional[int] = Form(default=None),
    batch_key: str = Form(default=""),
    laptop_name: str = Form(default=""),
    laptop_sku: str = Form(default=""),
    existing_dir: str = Form(default=""),
):
    """Store uploaded laptop photos durably in database (and optionally local Windows folder)."""
    mime_ext_map = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    ext_mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }

    local_target_dir: Path | None = None
    cleaned_dir = (existing_dir or "").strip()
    if not _is_cloud_runtime() and not is_postgres_mode():
        if cleaned_dir:
            local_target_dir = Path(cleaned_dir)
        else:
            base_images_dir = get_db_path().parent / "laptop_images"
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            slug_base = f"{laptop_sku}_{laptop_name}" if laptop_sku.strip() else laptop_name
            local_target_dir = base_images_dir / f"{_slugify_folder_name(slug_base)}_{stamp}"
        local_target_dir.mkdir(parents=True, exist_ok=True)

    saved_count = 0
    ts = now_iso()
    clean_batch = (batch_key or "").strip()
    if laptop_id is None and not clean_batch:
        clean_batch = f"b_{datetime.now().strftime('%Y%m%d%H%M%S%f')}"

    with get_db() as conn:
        for up in files:
            raw_name = Path(up.filename or "photo.jpg").name
            stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(raw_name).stem).strip("._") or "photo"
            ext = Path(raw_name).suffix.lower()
            if ext not in IMAGE_EXTENSIONS:
                ext = mime_ext_map.get((up.content_type or "").lower(), "")
            if ext not in IMAGE_EXTENSIONS:
                await up.close()
                continue

            raw_bytes = await up.read()
            await up.close()
            if not raw_bytes or len(raw_bytes) > 8 * 1024 * 1024:
                continue

            final_name = f"{stem}{ext}"
            content_type = ext_mime_map.get(ext, "image/jpeg")

            conn.execute(
                """
                INSERT INTO laptop_photos (
                    laptop_id, batch_key, filename, content_type, data, size_bytes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    laptop_id,
                    "" if laptop_id is not None else clean_batch,
                    final_name,
                    content_type,
                    raw_bytes,
                    len(raw_bytes),
                    ts,
                ),
            )

            if local_target_dir is not None:
                candidate = local_target_dir / final_name
                idx = 1
                while candidate.exists():
                    candidate = local_target_dir / f"{stem}_{idx}{ext}"
                    idx += 1
                candidate.write_bytes(raw_bytes)

            saved_count += 1

        if saved_count == 0:
            raise HTTPException(
                status_code=400,
                detail="Không có file ảnh hợp lệ nào (hỗ trợ .jpg, .png, .webp tối đa 8MB/ảnh).",
            )

        cloud_photos = _list_cloud_photos(conn, laptop_id=laptop_id, batch_key=clean_batch if laptop_id is None else None)

    dir_str = str(local_target_dir.resolve()) if local_target_dir is not None else cleaned_dir
    return {
        "batch_key": "" if laptop_id is not None else clean_batch,
        "cloud_photos": cloud_photos,
        "image_dir": dir_str,
        "images": list_images_in_dir(dir_str),
        "uploaded_count": saved_count,
    }


@app.get("/api/photos/{photo_id}")
def get_cloud_photo(photo_id: int, download: int = Query(default=0)):
    """Serve or download a stored laptop photo from database with immutable browser caching."""
    row = _run_readonly(
        lambda conn: conn.execute(
            "SELECT filename, content_type, data FROM laptop_photos WHERE id = ?",
            (photo_id,),
        ).fetchone()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh.")
    disp = "attachment" if download else "inline"
    return Response(
        content=bytes(row["data"]),
        media_type=row["content_type"] or "image/jpeg",
        headers={
            "Content-Disposition": f'{disp}; filename="{row["filename"]}"',
            "Cache-Control": "private, max-age=86400, immutable",
        },
    )


@app.delete("/api/photos/{photo_id}")
def delete_cloud_photo(photo_id: int):
    """Delete a stored photo from database."""
    with get_db() as conn:
        row = conn.execute("SELECT id FROM laptop_photos WHERE id = ?", (photo_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy ảnh.")
        conn.execute("DELETE FROM laptop_photos WHERE id = ?", (photo_id,))
    return {"deleted": True, "id": photo_id}


@app.get("/api/laptops/{laptop_id}/photos")
def list_laptop_all_photos(laptop_id: int):
    """Return both cloud DB photos and local folder filenames for a laptop."""
    with get_db() as conn:
        laptop = _get_laptop_or_404(conn, laptop_id)
        cloud_photos = _list_cloud_photos(conn, laptop_id=laptop_id)
    return {
        "cloud_photos": cloud_photos,
        "image_dir": laptop.get("image_dir") or "",
        "images": list_images_in_dir(laptop.get("image_dir") or ""),
    }


@app.get("/api/utils/pending-photos")
def list_pending_batch_photos(batch_key: str = Query(default="")):
    """Return uploaded photos attached to an unsaved modal batch_key."""
    if not batch_key.strip():
        return {"cloud_photos": []}
    with get_db() as conn:
        return {"cloud_photos": _list_cloud_photos(conn, batch_key=batch_key.strip())}


@app.post("/api/laptops/delete-image")
def delete_laptop_image_file(
    image_dir: str = Body(...),
    filename: str = Body(...),
):
    """Delete a specific image file inside the given local image directory."""
    cleaned = (image_dir or "").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Thiếu đường dẫn thư mục ảnh.")
    base_dir = Path(cleaned).resolve()
    target = (base_dir / filename).resolve()
    if target.parent != base_dir or target.suffix.lower() not in IMAGE_EXTENSIONS or not target.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy file ảnh.")
    target.unlink()
    return {"ok": True, "images": list_images_in_dir(str(base_dir))}


@app.post("/api/demo/seed")
def seed_demo_data():
    """Populate realistic sample laptops, groups, and an immediate demo reminder if empty."""
    with get_db() as conn:
        ts = now_iso()
        laptop_cnt = conn.execute("SELECT COUNT(*) FROM laptops").fetchone()[0]
        group_cnt = conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
        created_summary = {"laptops": 0, "groups": 0, "schedules": 0}

        if laptop_cnt == 0:
            demo_laptops = [
                (
                    "LT-001",
                    "ThinkPad X1 Carbon Gen 9",
                    "Lenovo",
                    "Intel Core i7-1185G7",
                    "16GB LPDDR4x",
                    "512GB SSD NVMe",
                    "",
                    "14 inch FHD+ IPS chống chói",
                    "Đẹp 98%, pin 5 tiếng, nguyên bản chưa sửa chữa",
                    14800000,
                    "Bao test 7 ngày, bảo hành 3 tháng",
                    "Cầu Giấy, Hà Nội",
                    "Inbox trực tiếp hoặc Zalo: 0912.345.678",
                    "",
                    "Siêu nhẹ 1.13kg, phím gõ êm, sạc Type-C zin theo máy",
                    "available",
                    ts,
                    ts,
                ),
                (
                    "LT-002",
                    "ASUS ROG Zephyrus G14 2023",
                    "ASUS",
                    "Ryzen 7 7735HS",
                    "16GB DDR5",
                    "512GB SSD NVMe Gen 4",
                    "RTX 4050 6GB",
                    "14 inch QHD+ 165Hz",
                    "Lướt đẹp 99%, fullbox, pin 94%",
                    23500000,
                    "Bao test 10 ngày, bảo hành 6 tháng",
                    "Bình Thạnh, TP.HCM",
                    "Xem máy trực tiếp tại nhà, nhắn tin/Zalo: 0988.111.222",
                    "",
                    "Gọn 1.65kg nhưng cân mượt edit 4K và game AAA",
                    "available",
                    ts,
                    ts,
                ),
            ]
            for row in demo_laptops:
                conn.execute(
                    """
                    INSERT INTO laptops (
                        sku, name, brand, cpu, ram, storage, gpu, screen, condition_text,
                        price_vnd, warranty, location, contact_note, image_dir, highlights,
                        status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    row,
                )
            created_summary["laptops"] = len(demo_laptops)

        if group_cnt == 0:
            demo_groups = [
                (
                    "Chợ Laptop Cũ Văn Phòng Hà Nội",
                    "https://www.facebook.com/groups/",
                    "Laptop Văn phòng",
                    0,
                    1,
                    1,
                    48,
                    "cam kết 100%,siêu rẻ",
                    "Đăng rõ cấu hình, ảnh thật, giá công khai.",
                    1,
                    ts,
                ),
                (
                    "Hội Mua Bán Laptop Gaming & Đồ Họa VN",
                    "https://www.facebook.com/groups/",
                    "Laptop Gaming",
                    1,
                    1,
                    1,
                    48,
                    "",
                    "Nhóm duyệt bài tự động/thủ công, hạn chế spam lặp.",
                    1,
                    ts,
                ),
                (
                    "Pass Đồ Công Nghệ Sinh Viên (Không để SĐT)",
                    "https://www.facebook.com/groups/",
                    "Sinh viên / Khu vực",
                    1,
                    1,
                    0,
                    72,
                    "bán gấp",
                    "Không gắn số điện thoại và link ngoài trong bài đăng.",
                    1,
                    ts,
                ),
            ]
            for g in demo_groups:
                conn.execute(
                    """
                    INSERT INTO groups (
                        name, url, category, requires_approval, allow_price,
                        allow_phone_link, cooldown_hours, banned_keywords, notes, is_active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    g,
                )
            created_summary["groups"] = len(demo_groups)

        # Create 1 due-now sample schedule item if schedule_queue is empty
        sched_cnt = conn.execute("SELECT COUNT(*) FROM schedule_queue").fetchone()[0]
        if sched_cnt == 0:
            laptop = dict(conn.execute("SELECT * FROM laptops ORDER BY id ASC LIMIT 1").fetchone())
            group = dict(conn.execute("SELECT * FROM groups ORDER BY id ASC LIMIT 1").fetchone())
            tpl = dict(conn.execute("SELECT * FROM templates ORDER BY id ASC LIMIT 1").fetchone())
            caption, cap_hash = render_laptop_caption(tpl["body"], laptop)
            due_str = datetime.now().strftime("%Y-%m-%dT%H:%M")
            warnings = check_post_safety(conn, laptop=laptop, group=group, caption=caption, scheduled_at=due_str)
            conn.execute(
                """
                INSERT INTO schedule_queue (
                    laptop_id, group_id, template_id, scheduled_at,
                    prepared_caption, caption_hash, status, notified, warnings_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', 1, ?, ?)
                """,
                (
                    laptop["id"],
                    group["id"],
                    tpl["id"],
                    due_str,
                    caption,
                    cap_hash,
                    json.dumps(warnings, ensure_ascii=False),
                    ts,
                ),
            )
            created_summary["schedules"] = 1

        return {"ok": True, "created": created_summary}
