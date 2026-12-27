"""Dual SQLite / PostgreSQL database adapter, schema migration, and default seed data."""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "app.db"
_POOL_LOCK = threading.Lock()
_PG_POOLS: dict[str, Any] = {}

DEFAULT_SETTINGS: dict[str, str] = {
    "daily_post_limit": "8",
    "min_interval_minutes": "12",
    "default_cooldown_hours": "48",
    "global_sensitive_words": (
        "cam kết 100%,hoàn tiền 100%,rẻ nhất thị trường,bán gấp cắt lỗ,"
        "ib nhận quà,tặng miễn phí,like share,hàng fake,super fake,like auth"
    ),
    "windows_toast_enabled": "1",
    "sound_alert_enabled": "1",
    "telegram_enabled": "0",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "allow_registration": "0",
}

DEFAULT_TEMPLATES: list[dict[str, str]] = [
    {
        "name": "Cấu hình gọn đẹp (Chuẩn mực)",
        "style": "Gọn gàng - Minh bạch",
        "body": (
            "{Em lên sóng|Góc pass lại|Cần bán nhanh|Mới về thêm} chiếc {name} {siêu gọn|nguyên bản|đẹp keng} cho anh chị em {làm việc, học tập|dùng văn phòng, học code}.\n\n"
            "• Cấu hình: {cpu} | RAM {ram} | SSD {storage}\n"
            "• Đồ họa & Màn: {gpu_line}{screen}\n"
            "• Tình trạng: {condition}\n"
            "• Bảo hành: {warranty}\n"
            "• Giá công khai: {price}\n\n"
            "{Xem máy trực tiếp|Test máy thoải mái} tại {location}.\n"
            "{contact}"
        ),
    },
    {
        "name": "Máy lướt văn phòng / Sinh viên",
        "style": "Thân thiện - Thực tế",
        "body": (
            "{Tìm chủ mới cho|Pass nhẹ lại em|Có sẵn em} {name} {ngoại hình còn rất mới|dùng kỹ, máy chạy êm ru}.\n"
            "{highlights_line}"
            "Thông số chi tiết để mọi người đỡ mất công hỏi lại:\n"
            "- Chip: {cpu}\n"
            "- RAM/Ổ cứng: {ram} / {storage}\n"
            "- Màn hình: {screen}\n"
            "- Tình trạng pin & máy: {condition}\n\n"
            "Giá ra đi: {price} ({warranty}).\n"
            "{Ai cần máy bền đẹp ghé xem tận nơi|Inbox hoặc gọi trực tiếp qua xem máy} tại {location}.\n"
            "{contact}"
        ),
    },
    {
        "name": "Gaming / Đồ họa (Nhấn mạnh test & hiệu năng)",
        "style": "Chuyên cấu hình - Tin cậy",
        "body": (
            "{Lên kèo|Còn sẵn} {name} {chiến mượt đồ họa, game nặng|hiệu năng ổn định, tản mát}.\n\n"
            "Cấu hình thực tế:\n"
            "▸ CPU: {cpu}\n"
            "▸ RAM: {ram} | SSD: {storage}\n"
            "▸ GPU: {gpu_or_onboard}\n"
            "▸ Màn hình: {screen}\n"
            "▸ Hiện trạng: {condition}\n\n"
            "Giá bán: {price} — {warranty}.\n"
            "{Khuyến khích qua xem và test trực tiếp máy|Hỗ trợ kiểm tra máy kỹ tại chỗ} ở {location}.\n"
            "{contact}"
        ),
    },
    {
        "name": "Tin ngắn không để SĐT/Link (Nhóm siết luật)",
        "style": "Tối giản - Không link/SĐT",
        "body": (
            "{Pass|Bán} {name} ({cpu} / {ram} / {storage}).\n"
            "{condition}. Màn {screen}.\n"
            "{highlights_line}"
            "Giá {price} - {warranty}. Giao dịch trực tiếp tại {location}.\n"
            "{Quan tâm bình luận hoặc nhắn tin trực tiếp giúp mình nhé|Bác nào cần xem máy inbox em gửi thêm ảnh chi tiết ạ}."
        ),
    },
]


class CompatRow(dict):
    """Dictionary row supporting both column-name lookup and positional integer indexing."""

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def translate_qmarks_to_percent(sql: str) -> str:
    """Convert SQLite `?` placeholders outside single-quoted literals to psycopg `%s`."""
    out: list[str] = []
    in_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "%":
            out.append("%%")
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _needs_returning_id(sql: str) -> bool:
    """Return True if an INSERT statement targets an `id`-keyed table and lacks RETURNING."""
    stripped = sql.strip().rstrip(";").strip()
    upper = stripped.upper()
    if not upper.startswith("INSERT INTO "):
        return False
    if "RETURNING" in upper or "ON CONFLICT" in upper:
        return False
    # settings table uses `key` as primary key, not `id`
    if upper.startswith("INSERT INTO SETTINGS"):
        return False
    return True


class _PgCursorWrapper:
    """Cursor wrapper mimicking sqlite3.Cursor (`fetchone`, `fetchall`, `lastrowid`)."""

    def __init__(self, cur: Any, lastrowid: int | None = None) -> None:
        self._cur = cur
        self.lastrowid = lastrowid

    def fetchone(self) -> CompatRow | None:
        row = self._cur.fetchone()
        return CompatRow(row) if row is not None else None

    def fetchall(self) -> list[CompatRow]:
        return [CompatRow(r) for r in self._cur.fetchall()]


class CompatConnection:
    """Unified connection wrapper over sqlite3 or psycopg v3 PostgreSQL."""

    def __init__(self, raw_conn: Any, is_postgres: bool) -> None:
        self._conn = raw_conn
        self.is_postgres = is_postgres

    def execute(self, sql: str, params: Any = ()) -> Any:
        if not self.is_postgres:
            return self._conn.execute(sql, params)

        pg_sql = translate_qmarks_to_percent(sql)
        cur = self._conn.cursor()
        lastrowid: int | None = None
        if _needs_returning_id(pg_sql):
            pg_sql = pg_sql.strip().rstrip(";") + " RETURNING id"
            cur.execute(pg_sql, tuple(params) if params is not None else ())
            ret = cur.fetchone()
            if ret is not None:
                lastrowid = ret["id"]
        else:
            cur.execute(pg_sql, tuple(params) if params is not None else ())
        return _PgCursorWrapper(cur, lastrowid=lastrowid)

    def executescript(self, script: str) -> None:
        if not self.is_postgres:
            self._conn.executescript(script)
            return
        cur = self._conn.cursor()
        for stmt in script.split(";"):
            cleaned = stmt.strip()
            if cleaned:
                cur.execute(cleaned)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def get_database_url(db_path: Path | str | None = None) -> str | None:
    """Return PostgreSQL URL if configured (unless explicit SQLite db_path override is passed)."""
    if db_path is not None:
        val = str(db_path)
        if val.startswith(("postgres://", "postgresql://")):
            return val
        return None
    env_url = (os.environ.get("DATABASE_URL") or "").strip()
    if env_url.startswith(("postgres://", "postgresql://")):
        return env_url
    return None


def is_postgres_mode(db_path: Path | str | None = None) -> bool:
    """True when running against PostgreSQL (e.g., Neon or Render Postgres)."""
    return get_database_url(db_path) is not None


def get_db_path(db_path: Path | str | None = None) -> Path:
    """Resolve the active local SQLite database file path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("LAPTOP_TOOL_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def _normalize_pg_url(pg_url: str) -> str:
    if pg_url.startswith("postgres://"):
        return pg_url.replace("postgres://", "postgresql://", 1)
    return pg_url


def _get_pg_pool(pg_url: str) -> Any:
    """Return or lazily initialize a resilient psycopg_pool ConnectionPool."""
    normalized = _normalize_pg_url(pg_url)
    with _POOL_LOCK:
        pool = _PG_POOLS.get(normalized)
        if pool is None:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool

            pool = ConnectionPool(
                conninfo=normalized,
                min_size=0,
                max_size=10,
                open=True,
                timeout=15.0,
                max_idle=90.0,
                kwargs={
                    "row_factory": dict_row,
                    "connect_timeout": 10,
                    "prepare_threshold": None,
                    "keepalives": 1,
                    "keepalives_idle": 25,
                    "keepalives_interval": 5,
                    "keepalives_count": 3,
                },
            )
            _PG_POOLS[normalized] = pool
        return pool


def is_transient_pg_error(exc: Exception) -> bool:
    """Return True if an exception indicates a dropped/stale PostgreSQL connection."""
    try:
        import psycopg

        return isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError))
    except ImportError:
        return False


def execute_batch_selects(conn: CompatConnection, queries: list[str]) -> list[list[CompatRow]]:
    """Run multiple parameterless SELECTs in a single network RTT on PostgreSQL."""
    if not queries:
        return []
    if not conn.is_postgres:
        return [[CompatRow(dict(r)) for r in conn.execute(sql).fetchall()] for sql in queries]

    combined = ";\n".join(q.strip().rstrip(";") for q in queries)
    cur = conn._conn.cursor()
    cur.execute(combined)
    results: list[list[CompatRow]] = []
    while True:
        results.append([CompatRow(r) for r in cur.fetchall()])
        if not cur.nextset():
            break
    return results


def close_pools() -> None:
    """Close any open PostgreSQL connection pools cleanly on app shutdown."""
    with _POOL_LOCK:
        for pool in _PG_POOLS.values():
            try:
                pool.close()
            except Exception:
                pass
        _PG_POOLS.clear()


def connect_db(db_path: Path | str | None = None) -> CompatConnection:
    """Open a configured SQLite or PostgreSQL connection."""
    pg_url = get_database_url(db_path)
    if pg_url:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(
            _normalize_pg_url(pg_url),
            row_factory=dict_row,
            connect_timeout=10,
            prepare_threshold=None,
        )
        return CompatConnection(conn, is_postgres=True)

    resolved = get_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return CompatConnection(conn, is_postgres=False)


@contextmanager
def get_db(db_path: Path | str | None = None, readonly: bool = False) -> Iterator[CompatConnection]:
    """Yield a pooled PostgreSQL connection (autocommit on readonly) or local SQLite connection."""
    pg_url = get_database_url(db_path)
    if pg_url:
        pool = _get_pg_pool(pg_url)
        with pool.connection() as raw_conn:
            if readonly and not raw_conn.autocommit:
                raw_conn.autocommit = True
                try:
                    yield CompatConnection(raw_conn, is_postgres=True)
                finally:
                    if not raw_conn.closed:
                        try:
                            raw_conn.autocommit = False
                        except Exception:
                            pass
            else:
                yield CompatConnection(raw_conn, is_postgres=True)
        return

    conn = connect_db(db_path)
    try:
        yield conn
        if not readonly:
            conn.commit()
    except Exception:
        if not readonly:
            conn.rollback()
        raise
    finally:
        conn.close()


def now_iso() -> str:
    """Return local ISO-8601 timestamp up to seconds."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def generate_next_sku(conn: CompatConnection) -> str:
    """Return the next unused human-friendly laptop SKU like LT-001, LT-002."""
    rows = conn.execute("SELECT sku FROM laptops WHERE sku != ''").fetchall()
    existing = {str(r["sku"]).strip().upper() for r in rows}
    max_num = 0
    for code in existing:
        if code.startswith("LT-") and code[3:].isdigit():
            max_num = max(max_num, int(code[3:]))
    idx = max(1, max_num + 1)
    while f"LT-{idx:03d}" in existing:
        idx += 1
    return f"LT-{idx:03d}"


def init_db(db_path: Path | str | None = None) -> None:
    """Create tables if missing, migrate columns safely, and seed defaults."""
    with get_db(db_path) as conn:
        pk_type = "SERIAL PRIMARY KEY" if conn.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        blob_type = "BYTEA" if conn.is_postgres else "BLOB"
        price_type = "BIGINT" if conn.is_postgres else "INTEGER"

        conn.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id {pk_type},
                username TEXT NOT NULL,
                display_name TEXT DEFAULT '',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS laptops (
                id {pk_type},
                sku TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL,
                brand TEXT DEFAULT '',
                cpu TEXT DEFAULT '',
                ram TEXT DEFAULT '',
                storage TEXT DEFAULT '',
                gpu TEXT DEFAULT '',
                screen TEXT DEFAULT '',
                condition_text TEXT DEFAULT '',
                price_vnd {price_type} NOT NULL DEFAULT 0,
                warranty TEXT DEFAULT '',
                location TEXT DEFAULT '',
                contact_note TEXT DEFAULT '',
                image_dir TEXT DEFAULT '',
                highlights TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'available',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS laptop_photos (
                id {pk_type},
                laptop_id INTEGER REFERENCES laptops(id) ON DELETE CASCADE,
                batch_key TEXT DEFAULT '',
                filename TEXT NOT NULL,
                content_type TEXT NOT NULL DEFAULT 'image/jpeg',
                data {blob_type} NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS groups (
                id {pk_type},
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                category TEXT DEFAULT '',
                requires_approval INTEGER NOT NULL DEFAULT 0,
                allow_price INTEGER NOT NULL DEFAULT 1,
                allow_phone_link INTEGER NOT NULL DEFAULT 1,
                cooldown_hours INTEGER NOT NULL DEFAULT 48,
                banned_keywords TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS templates (
                id {pk_type},
                name TEXT NOT NULL,
                style TEXT DEFAULT '',
                body TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS schedule_queue (
                id {pk_type},
                laptop_id INTEGER NOT NULL REFERENCES laptops(id) ON DELETE CASCADE,
                group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                template_id INTEGER REFERENCES templates(id) ON DELETE SET NULL,
                scheduled_at TEXT NOT NULL,
                prepared_caption TEXT DEFAULT '',
                caption_hash TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                notified INTEGER NOT NULL DEFAULT 0,
                warnings_json TEXT DEFAULT '[]',
                post_url TEXT DEFAULT '',
                posted_at TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS post_logs (
                id {pk_type},
                schedule_id INTEGER REFERENCES schedule_queue(id) ON DELETE SET NULL,
                laptop_id INTEGER NOT NULL,
                group_id INTEGER NOT NULL,
                template_id INTEGER,
                caption_snapshot TEXT NOT NULL,
                caption_hash TEXT NOT NULL,
                outcome TEXT NOT NULL,
                post_url TEXT DEFAULT '',
                logged_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # Safe migration for existing databases
        if conn.is_postgres:
            col_info = conn.execute(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = 'laptops' AND column_name = 'price_vnd'"
            ).fetchone()
            if col_info and str(col_info["data_type"]).lower() == "integer":
                conn.execute("ALTER TABLE laptops ALTER COLUMN price_vnd TYPE BIGINT")
        else:
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(laptops)").fetchall()}
            if "sku" not in cols:
                conn.execute("ALTER TABLE laptops ADD COLUMN sku TEXT NOT NULL DEFAULT ''")

        missing_sku_rows = conn.execute(
            "SELECT id FROM laptops WHERE TRIM(COALESCE(sku, '')) = '' ORDER BY id ASC"
        ).fetchall()
        for row in missing_sku_rows:
            candidate = f"LT-{row['id']:03d}"
            clash = conn.execute(
                "SELECT id FROM laptops WHERE LOWER(sku) = LOWER(?) AND id != ?",
                (candidate, row["id"]),
            ).fetchone()
            if clash is not None:
                candidate = generate_next_sku(conn)
            conn.execute("UPDATE laptops SET sku = ? WHERE id = ?", (candidate, row["id"]))

        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_laptops_sku_lower "
            "ON laptops((LOWER(sku))) WHERE TRIM(sku) != ''"
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_lower "
            "ON users((LOWER(username)))"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_laptop_photos_laptop_id ON laptop_photos(laptop_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_laptop_photos_batch_key ON laptop_photos(batch_key)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_schedule_queue_status_time ON schedule_queue(status, scheduled_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_post_logs_logged_at ON post_logs(logged_at DESC, id DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_post_logs_laptop_id ON post_logs(laptop_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_post_logs_group_id ON post_logs(group_id)"
        )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO NOTHING",
                (key, value),
            )

        existing_tpl = conn.execute("SELECT COUNT(*) FROM templates").fetchone()[0]
        if existing_tpl == 0:
            ts = now_iso()
            for tpl in DEFAULT_TEMPLATES:
                conn.execute(
                    """
                    INSERT INTO templates (name, style, body, is_active, created_at)
                    VALUES (?, ?, ?, 1, ?)
                    """,
                    (tpl["name"], tpl["style"], tpl["body"], ts),
                )


def load_settings(conn: CompatConnection) -> dict[str, str]:
    """Read all key-value settings into a dict with defaults applied."""
    merged = dict(DEFAULT_SETTINGS)
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    for row in rows:
        merged[row["key"]] = row["value"]
    return merged
