"""Template placeholder substitution, Spintax variation, and duplicate detection."""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any, Mapping

SPINTAX_PATTERN = re.compile(r"\{([^{}]*\|[^{}]*)\}")


def format_price_vnd(price_vnd: int | float | None) -> str:
    """Format an integer VND amount into readable Vietnamese currency text."""
    if not price_vnd or int(price_vnd) <= 0:
        return "Thương lượng"
    amount = int(price_vnd)
    return f"{amount:,}".replace(",", ".") + " đ"


def compute_caption_hash(text: str) -> str:
    """Return SHA-256 hash of whitespace-normalized lowercase caption text."""
    normalized = re.sub(r"\s+", " ", (text or "").strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def resolve_spintax(text: str, rng: random.Random | None = None) -> str:
    """Resolve nested or flat `{opt1|opt2|opt3}` spintax blocks randomly."""
    chooser = rng or random
    result = text
    # Resolve innermost `{a|b}` blocks iteratively so nested variations work cleanly.
    for _ in range(10):
        match_found = False

        def _pick(m: re.Match[str]) -> str:
            nonlocal match_found
            match_found = True
            options = [part for part in m.group(1).split("|")]
            return chooser.choice(options) if options else ""

        new_result = SPINTAX_PATTERN.sub(_pick, result)
        result = new_result
        if not match_found:
            break
    return result


def build_laptop_context(laptop: Mapping[str, Any]) -> dict[str, str]:
    """Build placeholder replacement mapping from a laptop record."""
    gpu = (laptop.get("gpu") or "").strip()
    highlights = (laptop.get("highlights") or "").strip()
    contact = (laptop.get("contact_note") or "").strip()
    price_text = format_price_vnd(laptop.get("price_vnd"))

    return {
        "sku": (laptop.get("sku") or "").strip(),
        "name": (laptop.get("name") or "").strip(),
        "brand": (laptop.get("brand") or "").strip(),
        "cpu": (laptop.get("cpu") or "Đang cập nhật").strip(),
        "ram": (laptop.get("ram") or "Đang cập nhật").strip(),
        "storage": (laptop.get("storage") or "Đang cập nhật").strip(),
        "gpu": gpu,
        "gpu_or_onboard": gpu if gpu else "Đồ họa tích hợp (Onboard)",
        "gpu_line": f"{gpu} | " if gpu else "",
        "screen": (laptop.get("screen") or "Đang cập nhật").strip(),
        "condition": (laptop.get("condition_text") or "Nguyên bản, hoạt động ổn định").strip(),
        "price": price_text,
        "warranty": (laptop.get("warranty") or "Bao test trực tiếp").strip(),
        "location": (laptop.get("location") or "Giao dịch trực tiếp").strip(),
        "contact": contact,
        "highlights": highlights,
        "highlights_line": f"✨ Điểm nổi bật: {highlights}\n\n" if highlights else "",
    }


def substitute_placeholders(template_body: str, context: Mapping[str, str]) -> str:
    """Replace `{key}` placeholders while preserving `{a|b}` spintax blocks."""
    result = template_body
    for key, val in context.items():
        result = result.replace("{" + key + "}", val)
    return result


def clean_rendered_text(text: str) -> str:
    """Normalize blank lines and trailing whitespace without destroying paragraphs."""
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def render_laptop_caption(
    template_body: str,
    laptop: Mapping[str, Any],
    existing_hashes: set[str] | None = None,
    rng: random.Random | None = None,
    max_attempts: int = 12,
) -> tuple[str, str]:
    """Render a laptop post caption with spintax variation avoiding known duplicate hashes."""
    context = build_laptop_context(laptop)
    with_fields = substitute_placeholders(template_body, context)

    last_caption = ""
    last_hash = ""
    for _ in range(max_attempts):
        candidate = clean_rendered_text(resolve_spintax(with_fields, rng=rng))
        cand_hash = compute_caption_hash(candidate)
        last_caption = candidate
        last_hash = cand_hash
        if not existing_hashes or cand_hash not in existing_hashes:
            return candidate, cand_hash

    return last_caption, last_hash
