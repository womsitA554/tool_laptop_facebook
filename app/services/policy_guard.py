"""Safety, group rule, duplicate, cooldown, and daily rate-limit checks."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Mapping

from app.database import CompatConnection, load_settings
from app.services.os_actions import list_images_in_dir
from app.services.spintax import compute_caption_hash

PHONE_REGEX = re.compile(r"(?:\+?84|0)(?:[\s.\-]?\d){8,10}")
URL_REGEX = re.compile(r"(?:https?://|www\.|zalo\.me|fb\.com|facebook\.com)", re.IGNORECASE)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(ts.strip(), fmt)
        except ValueError:
            continue
    return None


def check_post_safety(
    conn: CompatConnection,
    laptop: Mapping[str, Any],
    group: Mapping[str, Any] | None,
    caption: str,
    scheduled_at: str | None = None,
    reference_now: datetime | None = None,
) -> list[dict[str, str]]:
    """Run all compliance, anti-spam, cooldown, and asset checks before posting."""
    warnings: list[dict[str, str]] = []
    settings = load_settings(conn)
    now = reference_now or datetime.now()
    target_dt = _parse_iso(scheduled_at) or now
    caption_text = caption or ""
    caption_lower = caption_text.lower()
    cap_hash = compute_caption_hash(caption_text)

    # 1. Laptop availability check
    status = laptop.get("status", "available")
    if status == "sold":
        warnings.append(
            {
                "level": "danger",
                "code": "LAPTOP_SOLD",
                "message": f"Laptop '{laptop.get('name')}' đang ở trạng thái ĐÃ BÁN. Không nên đăng tiếp.",
            }
        )
    elif status == "deposited":
        warnings.append(
            {
                "level": "warning",
                "code": "LAPTOP_DEPOSITED",
                "message": f"Laptop '{laptop.get('name')}' đang ở trạng thái ĐÃ CỌC.",
            }
        )

    # 2. Image presence check (cloud DB photos or local image_dir)
    cloud_photo_cnt = 0
    if laptop.get("id"):
        cloud_photo_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM laptop_photos WHERE laptop_id = ?",
                (laptop["id"],),
            ).fetchone()[0]
        )

    image_dir = (laptop.get("image_dir") or "").strip()
    if cloud_photo_cnt == 0 and not image_dir:
        warnings.append(
            {
                "level": "info",
                "code": "NO_IMAGE_DIR",
                "message": "Chưa thêm ảnh cho laptop này (nên tải hoặc gắn ảnh thật đa góc).",
            }
        )
    elif cloud_photo_cnt == 0 and image_dir:
        images = list_images_in_dir(image_dir)
        if not images:
            warnings.append(
                {
                    "level": "warning",
                    "code": "EMPTY_IMAGE_DIR",
                    "message": f"Thư mục ảnh không tồn tại hoặc chưa có ảnh (.jpg/.png/.webp): {image_dir}",
                }
            )

    # 3. Sensitive keyword scan (global + group specific)
    global_words = [w.strip().lower() for w in settings.get("global_sensitive_words", "").split(",") if w.strip()]
    group_words = []
    if group and group.get("banned_keywords"):
        group_words = [w.strip().lower() for w in str(group.get("banned_keywords")).split(",") if w.strip()]

    matched_global = [w for w in global_words if w in caption_lower]
    matched_group = [w for w in group_words if w in caption_lower]
    if matched_global:
        warnings.append(
            {
                "level": "warning",
                "code": "SENSITIVE_KEYWORDS",
                "message": "Phát hiện từ khóa dễ bị bóp tương tác/đánh spam: " + ", ".join(matched_global),
            }
        )
    if matched_group:
        warnings.append(
            {
                "level": "danger",
                "code": "GROUP_BANNED_KEYWORDS",
                "message": "Vi phạm từ cấm riêng của nhóm: " + ", ".join(matched_group),
            }
        )

    # 4. Group specific rules (phone/link, price)
    if group:
        if not bool(group.get("allow_phone_link", 1)):
            has_phone = bool(PHONE_REGEX.search(caption_text))
            has_url = bool(URL_REGEX.search(caption_text))
            if has_phone or has_url:
                warnings.append(
                    {
                        "level": "danger",
                        "code": "GROUP_FORBIDS_PHONE_OR_LINK",
                        "message": f"Nhóm '{group.get('name')}' không cho để SĐT hoặc link trong bài.",
                    }
                )
        if not bool(group.get("allow_price", 1)):
            if re.search(r"\d[\d.,]*\s*(?:đ|vnđ|tr|triệu|k\b)", caption_lower):
                warnings.append(
                    {
                        "level": "warning",
                        "code": "GROUP_FORBIDS_PRICE",
                        "message": f"Nhóm '{group.get('name')}' không cho ghi giá công khai trực tiếp.",
                    }
                )
        elif not laptop.get("price_vnd"):
            warnings.append(
                {
                    "level": "info",
                    "code": "MISSING_PRICE",
                    "message": "Nhóm cho phép công khai giá nhưng laptop đang để 'Thương lượng'.",
                }
            )

        # 5. Group cooldown check against recent post_logs
        cooldown_hours = int(group.get("cooldown_hours") or settings.get("default_cooldown_hours") or 48)
        last_group_post = conn.execute(
            """
            SELECT logged_at FROM post_logs
            WHERE group_id = ? AND outcome IN ('posted', 'awaiting_approval')
            ORDER BY logged_at DESC LIMIT 1
            """,
            (group["id"],),
        ).fetchone()
        if last_group_post:
            last_dt = _parse_iso(last_group_post["logged_at"])
            if last_dt is not None:
                elapsed_hours = (target_dt - last_dt).total_seconds() / 3600.0
                if elapsed_hours < cooldown_hours:
                    remain = max(0.5, cooldown_hours - elapsed_hours)
                    warnings.append(
                        {
                            "level": "warning",
                            "code": "GROUP_COOLDOWN",
                            "message": (
                                f"Nhóm '{group.get('name')}' vừa đăng cách đây {max(0.0, elapsed_hours):.1f}h "
                                f"(nên nghỉ {cooldown_hours}h, còn khoảng {remain:.1f}h)."
                            ),
                        }
                    )

        # 6. Duplicate caption hash in same group
        same_group_dup = conn.execute(
            """
            SELECT logged_at FROM post_logs
            WHERE group_id = ? AND caption_hash = ? AND outcome IN ('posted', 'awaiting_approval')
            ORDER BY logged_at DESC LIMIT 1
            """,
            (group["id"], cap_hash),
        ).fetchone()
        if same_group_dup:
            warnings.append(
                {
                    "level": "danger",
                    "code": "DUPLICATE_IN_GROUP",
                    "message": "Nội dung bài viết giống hệt 100% bài đã đăng trước đó trong cùng nhóm! Hãy bấm Xào lại nội dung.",
                }
            )

    # 7. Recent global duplicate check (7 days across all groups)
    seven_days_ago = (target_dt - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
    global_dup = conn.execute(
        """
        SELECT COUNT(*) FROM post_logs
        WHERE caption_hash = ? AND logged_at >= ? AND outcome IN ('posted', 'awaiting_approval')
        """,
        (cap_hash, seven_days_ago),
    ).fetchone()[0]
    if global_dup > 0 and not any(w["code"] == "DUPLICATE_IN_GROUP" for w in warnings):
        warnings.append(
            {
                "level": "warning",
                "code": "DUPLICATE_RECENT_GLOBAL",
                "message": "Nội dung này trùng 100% với bài đã đăng trong 7 ngày gần đây ở nhóm khác. Nên tạo biến thể mới.",
            }
        )

    # 8. Daily post cap & minimum interval check
    daily_limit = int(settings.get("daily_post_limit") or 8)
    target_day = target_dt.strftime("%Y-%m-%d")
    posted_today = conn.execute(
        """
        SELECT COUNT(*) FROM post_logs
        WHERE substr(logged_at, 1, 10) = ? AND outcome IN ('posted', 'awaiting_approval')
        """,
        (target_day,),
    ).fetchone()[0]
    if posted_today >= daily_limit:
        warnings.append(
            {
                "level": "danger",
                "code": "DAILY_LIMIT_REACHED",
                "message": f"Ngày {target_day} đã đăng {posted_today}/{daily_limit} bài (đạt ngưỡng an toàn).",
            }
        )

    min_interval = int(settings.get("min_interval_minutes") or 12)
    recent_log = conn.execute(
        """
        SELECT logged_at FROM post_logs
        WHERE outcome IN ('posted', 'awaiting_approval')
        ORDER BY logged_at DESC LIMIT 1
        """
    ).fetchone()
    if recent_log:
        recent_dt = _parse_iso(recent_log["logged_at"])
        if recent_dt is not None:
            gap_mins = abs((target_dt - recent_dt).total_seconds()) / 60.0
            if gap_mins < min_interval:
                warnings.append(
                    {
                        "level": "warning",
                        "code": "TOO_FAST_INTERVAL",
                        "message": f"Bài gần nhất chỉ cách {gap_mins:.0f} phút (khuyến nghị giãn tối thiểu {min_interval} phút).",
                    }
                )

    return warnings
