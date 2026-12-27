"""Unit tests for Policy Guard safety checks, cooldowns, and rate limits."""

from datetime import datetime, timedelta

from app.database import get_db, init_db
from app.services.policy_guard import check_post_safety
from app.services.spintax import compute_caption_hash


def test_policy_guard_detects_sold_keywords_rules_and_cooldown(tmp_path):
    db_path = tmp_path / "guard.db"
    init_db(db_path)

    now = datetime(2026, 12, 27, 15, 0, 0)
    recent_time = (now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S")
    caption = "Bán gấp cắt lỗ ThinkPad giá 12.000.000 đ, gọi 0912345678 hoặc https://zalo.me/abc"
    cap_hash = compute_caption_hash(caption)

    with get_db(db_path) as conn:
        conn.execute(
            "UPDATE settings SET value = '1' WHERE key = 'daily_post_limit'"
        )
        conn.execute(
            """
            INSERT INTO laptops (name, price_vnd, status, created_at, updated_at)
            VALUES ('ThinkPad Test', 12000000, 'sold', ?, ?)
            """,
            (recent_time, recent_time),
        )
        laptop = dict(conn.execute("SELECT * FROM laptops ORDER BY id DESC LIMIT 1").fetchone())

        conn.execute(
            """
            INSERT INTO groups (
                name, url, allow_price, allow_phone_link, cooldown_hours, banned_keywords, created_at
            ) VALUES ('Nhóm Siết Luật', 'https://facebook.com/groups/1', 0, 0, 48, 'cắt lỗ', ?)
            """,
            (recent_time,),
        )
        group = dict(conn.execute("SELECT * FROM groups ORDER BY id DESC LIMIT 1").fetchone())

        conn.execute(
            """
            INSERT INTO post_logs (
                laptop_id, group_id, caption_snapshot, caption_hash, outcome, logged_at
            ) VALUES (?, ?, ?, ?, 'posted', ?)
            """,
            (laptop["id"], group["id"], caption, cap_hash, recent_time),
        )

        warnings = check_post_safety(
            conn,
            laptop=laptop,
            group=group,
            caption=caption,
            scheduled_at=now.strftime("%Y-%m-%dT%H:%M:%S"),
            reference_now=now,
        )
        codes = {w["code"] for w in warnings}

    assert "LAPTOP_SOLD" in codes
    assert "SENSITIVE_KEYWORDS" in codes
    assert "GROUP_BANNED_KEYWORDS" in codes
    assert "GROUP_FORBIDS_PHONE_OR_LINK" in codes
    assert "GROUP_FORBIDS_PRICE" in codes
    assert "GROUP_COOLDOWN" in codes
    assert "DUPLICATE_IN_GROUP" in codes
    assert "DAILY_LIMIT_REACHED" in codes
    assert "TOO_FAST_INTERVAL" in codes
