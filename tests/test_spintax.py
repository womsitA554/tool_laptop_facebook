"""Unit tests for Spintax rendering, placeholder substitution, and duplicate avoidance."""

import random

from app.services.spintax import (
    compute_caption_hash,
    format_price_vnd,
    render_laptop_caption,
    resolve_spintax,
)


def test_format_price_vnd():
    assert format_price_vnd(14500000) == "14.500.000 đ"
    assert format_price_vnd(0) == "Thương lượng"
    assert format_price_vnd(None) == "Thương lượng"


def test_nested_spintax_resolution():
    rng = random.Random(42)
    text = "{Xin chào|Chào {bạn|anh chị}}, cần bán {máy|laptop}."
    out = resolve_spintax(text, rng=rng)
    assert "{" not in out and "}" not in out
    assert "cần bán" in out


def test_render_laptop_caption_avoids_existing_hash():
    laptop = {
        "sku": "LT-009",
        "name": "ThinkPad X1 Carbon Gen 9",
        "brand": "Lenovo",
        "cpu": "i7-1185G7",
        "ram": "16GB",
        "storage": "512GB",
        "gpu": "",
        "screen": "14 inch FHD+",
        "condition_text": "Đẹp 98%",
        "price_vnd": 14800000,
        "warranty": "BH 3 tháng",
        "location": "Hà Nội",
        "contact_note": "Inbox trực tiếp",
        "highlights": "Siêu nhẹ",
    }
    tpl = "{Mới về|Cần bán|Góc pass} [{sku}] {name} giá {price}. {gpu_or_onboard}. {highlights_line}"
    cap1, hash1 = render_laptop_caption(tpl, laptop, rng=random.Random(1))
    cap2, hash2 = render_laptop_caption(tpl, laptop, existing_hashes={hash1}, rng=random.Random(1))

    assert "[LT-009]" in cap1
    assert "ThinkPad X1 Carbon Gen 9" in cap1
    assert "14.800.000 đ" in cap1
    assert "Đồ họa tích hợp (Onboard)" in cap1
    assert hash2 != hash1
    assert compute_caption_hash(cap2) == hash2
