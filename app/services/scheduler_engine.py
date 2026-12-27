"""Smart schedule generation with cooldown/rate-limit protection and due reminder loop."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.database import CompatConnection, get_db, load_settings, now_iso
from app.models import SmartGenerateRequest
from app.services.os_actions import send_telegram_message, send_windows_toast
from app.services.policy_guard import check_post_safety
from app.services.spintax import render_laptop_caption


def parse_local_dt(value: str | None) -> datetime:
    """Parse ISO date-time string or default to 2 minutes from now."""
    if not value:
        return (datetime.now() + timedelta(minutes=2)).replace(second=0, microsecond=0)
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    raise ValueError(f"Định dạng thời gian không hợp lệ: {value}")


def get_recent_caption_hashes(conn: CompatConnection) -> set[str]:
    """Collect caption hashes already logged or queued to avoid duplicates."""
    rows = conn.execute(
        "SELECT caption_hash FROM post_logs WHERE caption_hash != '' "
        "UNION SELECT caption_hash FROM schedule_queue WHERE caption_hash != ''"
    ).fetchall()
    return {row[0] for row in rows if row[0]}


def generate_smart_schedule(
    conn: CompatConnection,
    req: SmartGenerateRequest,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Build a spaced, cooldown-respecting queue of laptop group posts."""
    chooser = rng or random
    settings = load_settings(conn)
    daily_limit = int(settings.get("daily_post_limit") or 8)
    min_interval = int(settings.get("min_interval_minutes") or 12)
    effective_interval = max(req.interval_minutes, min_interval)

    laptop_rows = [
        dict(row)
        for row in conn.execute(
            f"SELECT * FROM laptops WHERE id IN ({','.join('?' for _ in req.laptop_ids)})",
            req.laptop_ids,
        ).fetchall()
    ]
    available_laptops = [l for l in laptop_rows if l["status"] == "available"]
    if not available_laptops:
        return {"created": [], "skipped_reasons": ["Không có laptop nào ở trạng thái 'Đang bán'."]}

    group_rows = [
        dict(row)
        for row in conn.execute(
            f"SELECT * FROM groups WHERE id IN ({','.join('?' for _ in req.group_ids)}) AND is_active = 1",
            req.group_ids,
        ).fetchall()
    ]
    if not group_rows:
        return {"created": [], "skipped_reasons": ["Không có hội nhóm nào đang hoạt động được chọn."]}

    templates = [
        dict(row)
        for row in conn.execute("SELECT * FROM templates WHERE is_active = 1 ORDER BY id ASC").fetchall()
    ]
    if not templates:
        return {"created": [], "skipped_reasons": ["Chưa có mẫu nội dung hoạt động nào."]}

    start_dt = parse_local_dt(req.start_at)
    existing_hashes = get_recent_caption_hashes(conn)
    created_items: list[dict[str, Any]] = []
    skipped_reasons: list[str] = []

    current_dt = start_dt
    pair_candidates: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for g_idx, group in enumerate(group_rows):
        laptop = available_laptops[g_idx % len(available_laptops)]
        pair_candidates.append((laptop, group))

    # Track daily counts per date string across both existing DB and newly generated slots.
    daily_counts: dict[str, int] = {}

    def _day_count(day_str: str) -> int:
        if day_str not in daily_counts:
            logged_cnt = conn.execute(
                "SELECT COUNT(*) FROM post_logs WHERE substr(logged_at, 1, 10) = ? AND outcome IN ('posted', 'awaiting_approval')",
                (day_str,),
            ).fetchone()[0]
            queued_cnt = conn.execute(
                "SELECT COUNT(*) FROM schedule_queue WHERE substr(scheduled_at, 1, 10) = ? AND status IN ('pending', 'prepared')",
                (day_str,),
            ).fetchone()[0]
            daily_counts[day_str] = int(logged_cnt) + int(queued_cnt)
        return daily_counts[day_str]

    for idx, (laptop, group) in enumerate(pair_candidates):
        if len(created_items) >= req.max_posts:
            break

        day_key = current_dt.strftime("%Y-%m-%d")
        if req.respect_daily_limit and _day_count(day_key) >= daily_limit:
            skipped_reasons.append(
                f"Đã chạm ngưỡng {daily_limit} bài/ngày cho ngày {day_key} — dừng xếp thêm."
            )
            break

        # Check group cooldown before scheduling
        if req.respect_cooldown:
            cooldown_h = int(group.get("cooldown_hours") or settings.get("default_cooldown_hours") or 48)
            last_post = conn.execute(
                """
                SELECT logged_at FROM post_logs
                WHERE group_id = ? AND outcome IN ('posted', 'awaiting_approval')
                ORDER BY logged_at DESC LIMIT 1
                """,
                (group["id"],),
            ).fetchone()
            if last_post:
                last_dt = parse_local_dt(last_post["logged_at"])
                elapsed_h = (current_dt - last_dt).total_seconds() / 3600.0
                if elapsed_h < cooldown_h:
                    skipped_reasons.append(
                        f"Bỏ qua nhóm '{group['name']}' (đang trong thời gian nghỉ {cooldown_h}h)."
                    )
                    continue

        # Choose a suitable template (prefer no-phone template if group forbids phone/link)
        eligible_tpls = templates
        if not bool(group.get("allow_phone_link", 1)):
            no_link_tpls = [t for t in templates if "không" in t["name"].lower() or "tối giản" in t["style"].lower()]
            if no_link_tpls:
                eligible_tpls = no_link_tpls
        template = eligible_tpls[idx % len(eligible_tpls)]

        caption, cap_hash = render_laptop_caption(
            template["body"],
            laptop,
            existing_hashes=existing_hashes,
            rng=chooser,
        )
        existing_hashes.add(cap_hash)

        scheduled_iso = current_dt.strftime("%Y-%m-%dT%H:%M")
        warnings = check_post_safety(
            conn,
            laptop=laptop,
            group=group,
            caption=caption,
            scheduled_at=scheduled_iso,
        )

        cursor = conn.execute(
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
                scheduled_iso,
                caption,
                cap_hash,
                json.dumps(warnings, ensure_ascii=False),
                now_iso(),
            ),
        )
        daily_counts[day_key] = _day_count(day_key) + 1
        created_items.append(
            {
                "id": cursor.lastrowid,
                "laptop_id": laptop["id"],
                "laptop_sku": laptop.get("sku", ""),
                "laptop_name": laptop["name"],
                "group_id": group["id"],
                "group_name": group["name"],
                "scheduled_at": scheduled_iso,
                "warnings_count": len(warnings),
            }
        )

        # Add natural random jitter (1 to 4 extra minutes) on top of safe spacing
        jitter = chooser.randint(1, 4)
        current_dt = current_dt + timedelta(minutes=effective_interval + jitter)

    return {"created": created_items, "skipped_reasons": skipped_reasons}


def run_due_notifications_once(db_path: Path | str | None = None, reference_now: datetime | None = None) -> list[dict[str, Any]]:
    """Find due pending schedule items, mark them notified, and dispatch Windows/Telegram alerts."""
    now = reference_now or datetime.now()
    now_str = now.strftime("%Y-%m-%dT%H:%M")
    triggered: list[dict[str, Any]] = []

    with get_db(db_path) as conn:
        settings = load_settings(conn)
        due_rows = conn.execute(
            """
            SELECT sq.id, sq.scheduled_at, l.sku AS laptop_sku, l.name AS laptop_name, g.name AS group_name
            FROM schedule_queue sq
            JOIN laptops l ON l.id = sq.laptop_id
            JOIN groups g ON g.id = sq.group_id
            WHERE sq.status = 'pending' AND sq.notified = 0 AND sq.scheduled_at <= ?
            ORDER BY sq.scheduled_at ASC
            """,
            (now_str,),
        ).fetchall()

        for row in due_rows:
            conn.execute("UPDATE schedule_queue SET notified = 1 WHERE id = ?", (row["id"],))
            item = {
                "id": row["id"],
                "scheduled_at": row["scheduled_at"],
                "laptop_sku": row["laptop_sku"],
                "laptop_name": row["laptop_name"],
                "group_name": row["group_name"],
            }
            triggered.append(item)

            prefix = f"[{row['laptop_sku']}] " if row["laptop_sku"] else ""
            title = f"Đến giờ đăng: {prefix}{row['laptop_name']}"
            body = f"Nhóm: {row['group_name']} ({row['scheduled_at'][-5:]}) — Mở app để bấm 1-Click Chuẩn bị."
            if settings.get("windows_toast_enabled", "1") == "1":
                send_windows_toast(title, body)
            if settings.get("telegram_enabled", "0") == "1":
                send_telegram_message(
                    settings.get("telegram_bot_token", ""),
                    settings.get("telegram_chat_id", ""),
                    f"💻 {title}\n📌 {body}",
                )

    return triggered
