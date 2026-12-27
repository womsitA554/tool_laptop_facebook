"""End-to-end API workflow tests using an isolated SQLite database."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.scheduler_engine import run_due_notifications_once


@pytest.fixture()
def anon_client(tmp_path, monkeypatch):
    db_path = tmp_path / "test_app.db"
    monkeypatch.setenv("LAPTOP_TOOL_DB_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(app) as test_client:
        yield test_client, tmp_path


@pytest.fixture()
def client(anon_client):
    tc, tmp_path = anon_client
    reg = tc.post(
        "/api/auth/register",
        json={"username": "admin", "password": "secret123", "display_name": "Shop Owner"},
    )
    assert reg.status_code == 201
    yield tc, tmp_path


def test_full_laptop_group_schedule_prepare_complete_flow(client):
    tc, tmp_path = client

    # Create sample image directory with one dummy PNG file
    img_dir = tmp_path / "x1_photos"
    img_dir.mkdir()
    (img_dir / "front.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    # 1. Root page serves UI and dashboard initially has 0 laptops and 4 seeded templates
    root_res = tc.get("/")
    assert root_res.status_code == 200
    assert "Laptop Group Assistant" in root_res.text
    dash = tc.get("/api/dashboard").json()
    assert dash["total_laptops"] == 0
    tpls = tc.get("/api/templates").json()
    assert len(tpls) == 4

    # 2. Add a laptop
    laptop_res = tc.post(
        "/api/laptops",
        json={
            "name": "Dell XPS 13 9310",
            "brand": "Dell",
            "cpu": "i7-1165G7",
            "ram": "16GB",
            "storage": "512GB",
            "screen": "13.4 inch FHD+",
            "condition_text": "Đẹp 99%",
            "price_vnd": 16500000,
            "warranty": "BH 3 tháng",
            "location": "TP.HCM",
            "contact_note": "Inbox trực tiếp",
            "image_dir": str(img_dir),
            "status": "available",
        },
    )
    assert laptop_res.status_code == 201
    laptop = laptop_res.json()

    # Check image listing & traversal protection
    imgs = tc.get(f"/api/laptops/{laptop['id']}/images").json()
    assert imgs["images"] == ["front.png"]
    assert tc.get(f"/api/laptops/{laptop['id']}/images/front.png").status_code == 200
    assert tc.get(f"/api/laptops/{laptop['id']}/images/..%5Ctest_app.db").status_code == 404

    # 3. Add two groups
    g1 = tc.post(
        "/api/groups",
        json={
            "name": "Chợ Laptop Sài Gòn",
            "url": "https://www.facebook.com/groups/sample1",
            "cooldown_hours": 48,
        },
    ).json()
    g2 = tc.post(
        "/api/groups",
        json={
            "name": "Pass Đồ Công Nghệ (Không SĐT)",
            "url": "https://www.facebook.com/groups/sample2",
            "allow_phone_link": False,
            "cooldown_hours": 48,
        },
    ).json()

    # 4. Smart schedule generation
    start_dt = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
    gen = tc.post(
        "/api/schedule/smart-generate",
        json={
            "laptop_ids": [laptop["id"]],
            "group_ids": [g1["id"], g2["id"]],
            "start_at": start_dt,
            "interval_minutes": 15,
            "max_posts": 5,
        },
    ).json()
    assert len(gen["created"]) == 2
    s1_id = gen["created"][0]["id"]
    s2_id = gen["created"][1]["id"]

    # 5. Spin caption produces updated text
    spin_res = tc.post(f"/api/schedule/{s1_id}/spin", json={}).json()
    assert "Dell XPS 13 9310" in spin_res["caption"]

    # 6. Prepare (1-Click) without launching OS Explorer/clipboard in CI test
    prep = tc.post(
        f"/api/schedule/{s1_id}/prepare",
        json={"open_explorer": False, "copy_clipboard": False},
    ).json()
    assert prep["group_url"] == "https://www.facebook.com/groups/sample1"
    assert prep["images"] == ["front.png"]

    # 7. Complete post and verify history + group cooldown
    comp = tc.post(
        f"/api/schedule/{s1_id}/complete",
        json={"outcome": "posted", "post_url": "https://www.facebook.com/groups/sample1/posts/999"},
    ).json()
    assert comp["ok"] is True

    hist = tc.get("/api/history").json()
    assert len(hist) == 1
    assert hist[0]["outcome"] == "posted"

    groups_after = tc.get("/api/groups").json()
    g1_after = next(g for g in groups_after if g["id"] == g1["id"])
    assert g1_after["cooldown_remaining_hours"] > 47.0

    # 8. Marking laptop sold automatically skips remaining pending schedules
    tc.put(f"/api/laptops/{laptop['id']}", json={"status": "sold"})
    sched_all = tc.get("/api/schedule?status=all").json()
    s2_after = next(s for s in sched_all if s["id"] == s2_id)
    assert s2_after["status"] == "skipped"


def test_due_notification_and_demo_seed(client, monkeypatch):
    tc, tmp_path = client
    monkeypatch.setattr("app.services.scheduler_engine.send_windows_toast", lambda *_: True)

    seed = tc.post("/api/demo/seed").json()
    assert seed["ok"] is True
    assert seed["created"]["laptops"] == 2
    assert seed["created"]["groups"] == 3
    assert seed["created"]["schedules"] == 1

    # Add an un-notified due item and run check
    laptops = tc.get("/api/laptops").json()
    groups = tc.get("/api/groups").json()
    due_str = (datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    tc.post(
        "/api/schedule",
        json={
            "laptop_id": laptops[0]["id"],
            "group_id": groups[1]["id"],
            "scheduled_at": due_str,
        },
    )
    triggered = run_due_notifications_once(tmp_path / "test_app.db")
    assert len(triggered) == 1
    assert triggered[0]["laptop_name"] == laptops[0]["name"]


def test_laptop_image_upload_preview_and_delete(client):
    tc, tmp_path = client

    up_res = tc.post(
        "/api/laptops/upload-images",
        data={"laptop_name": "ThinkPad X1 Carbon Gen 9", "existing_dir": ""},
        files=[
            ("files", ("top.png", b"\x89PNG\r\n\x1a\n", "image/png")),
            ("files", ("side.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")),
            ("files", ("bad.txt", b"not an image", "text/plain")),
        ],
    )
    assert up_res.status_code == 200
    data = up_res.json()
    assert data["uploaded_count"] == 2
    assert sorted(data["images"]) == ["side.jpg", "top.png"]
    image_dir = data["image_dir"]
    assert Path(image_dir).parent.name == "laptop_images"

    scan = tc.get("/api/utils/folder-images", params={"path": image_dir}).json()
    assert scan["exists"] is True
    assert sorted(scan["images"]) == ["side.jpg", "top.png"]

    prev = tc.get("/api/utils/preview-image", params={"path": image_dir, "filename": "top.png"})
    assert prev.status_code == 200
    assert tc.get("/api/utils/preview-image", params={"path": image_dir, "filename": "..\\test_app.db"}).status_code == 404

    del_res = tc.post("/api/laptops/delete-image", json={"image_dir": image_dir, "filename": "side.jpg"})
    assert del_res.status_code == 200
    assert del_res.json()["images"] == ["top.png"]

    # Cloud DB photos also saved and attached via batch_key when creating a laptop
    up_cloud = tc.post(
        "/api/laptops/upload-images",
        data={"laptop_name": "Batch Machine", "existing_dir": ""},
        files=[("files", ("cloud_only.png", b"\x89PNG\r\n\x1a\n", "image/png"))],
    ).json()
    batch_key = up_cloud["batch_key"]
    assert batch_key
    assert len(up_cloud["cloud_photos"]) == 1

    created = tc.post(
        "/api/laptops",
        json={"name": "Batch Machine", "photo_batch_key": batch_key},
    ).json()
    photos = tc.get(f"/api/laptops/{created['id']}/photos").json()["cloud_photos"]
    assert len(photos) == 1
    photo_id = photos[0]["id"]
    assert tc.get(f"/api/photos/{photo_id}").status_code == 200
    assert tc.delete(f"/api/photos/{photo_id}").status_code == 200
    assert tc.get(f"/api/photos/{photo_id}").status_code == 404


def test_laptop_sku_autogeneration_uniqueness_and_migration(client):
    tc, tmp_path = client

    # Two identical machines auto-get distinct LT-001 and LT-002 SKUs
    r1 = tc.post(
        "/api/laptops",
        json={"name": "ThinkPad X1 Carbon Gen 9", "cpu": "i7-1185G7", "ram": "16GB", "storage": "512GB"},
    )
    assert r1.status_code == 201
    assert r1.json()["sku"] == "LT-001"

    r2 = tc.post(
        "/api/laptops",
        json={"name": "ThinkPad X1 Carbon Gen 9", "cpu": "i7-1185G7", "ram": "16GB", "storage": "512GB"},
    )
    assert r2.status_code == 201
    assert r2.json()["sku"] == "LT-002"

    # Next suggested SKU endpoint returns LT-003
    assert tc.get("/api/laptops/next-sku").json()["next_sku"] == "LT-003"

    # Duplicate SKU (case-insensitive) is rejected cleanly
    dup = tc.post("/api/laptops", json={"sku": "lt-001", "name": "Dell XPS 13"})
    assert dup.status_code == 400

    # Custom SKU works and is uppercased
    r3 = tc.post("/api/laptops", json={"sku": "tag-9921", "name": "Dell Latitude 7420"})
    assert r3.status_code == 201
    assert r3.json()["sku"] == "TAG-9921"

    # Legacy DB without sku column migrates cleanly in init_db
    import sqlite3
    from app.database import init_db

    legacy_db = tmp_path / "legacy.db"
    con = sqlite3.connect(str(legacy_db))
    con.execute(
        """
        CREATE TABLE laptops (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            brand TEXT DEFAULT '',
            cpu TEXT DEFAULT '',
            ram TEXT DEFAULT '',
            storage TEXT DEFAULT '',
            gpu TEXT DEFAULT '',
            screen TEXT DEFAULT '',
            condition_text TEXT DEFAULT '',
            price_vnd INTEGER NOT NULL DEFAULT 0,
            warranty TEXT DEFAULT '',
            location TEXT DEFAULT '',
            contact_note TEXT DEFAULT '',
            image_dir TEXT DEFAULT '',
            highlights TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'available',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    con.execute(
        "INSERT INTO laptops (name, created_at, updated_at) VALUES ('Legacy Machine', '2026-12-27T00:00:00', '2026-12-27T00:00:00')"
    )
    con.commit()
    con.close()

    init_db(legacy_db)
    con2 = sqlite3.connect(str(legacy_db))
    sku_val = con2.execute("SELECT sku FROM laptops WHERE id = 1").fetchone()[0]
    con2.close()
    assert sku_val == "LT-001"


def test_auth_registration_lock_login_logout_and_password_change(anon_client):
    tc, _ = anon_client

    # Health & initial auth status are public; data endpoints require login
    assert tc.get("/api/health").status_code == 200
    st0 = tc.get("/api/auth/status").json()
    assert st0["authenticated"] is False
    assert st0["has_users"] is False
    assert st0["registration_open"] is True
    assert tc.get("/api/laptops").status_code == 401

    # Register initial owner
    reg1 = tc.post(
        "/api/auth/register",
        json={"username": "owner", "password": "password123", "display_name": "Chu Shop"},
    )
    assert reg1.status_code == 201
    assert tc.get("/api/laptops").status_code == 200

    # Logout and verify public registration is now locked
    tc.post("/api/auth/logout")
    assert tc.get("/api/laptops").status_code == 401
    st1 = tc.get("/api/auth/status").json()
    assert st1["has_users"] is True
    assert st1["registration_open"] is False

    reg2 = tc.post("/api/auth/register", json={"username": "stranger", "password": "password123"})
    assert reg2.status_code == 403

    # Wrong password fails, right password succeeds
    bad = tc.post("/api/auth/login", json={"username": "owner", "password": "wrong"})
    assert bad.status_code == 401
    ok = tc.post("/api/auth/login", json={"username": "owner", "password": "password123"})
    assert ok.status_code == 200

    # Change password works and settings hides auth_secret_key
    settings_res = tc.get("/api/settings").json()
    assert "auth_secret_key" not in settings_res
    cp = tc.post(
        "/api/auth/change-password",
        json={"current_password": "password123", "new_password": "newpassword456"},
    )
    assert cp.status_code == 200
    tc.post("/api/auth/logout")
    assert tc.post("/api/auth/login", json={"username": "owner", "password": "newpassword456"}).status_code == 200


def test_postgres_sql_translator_and_compat_row():
    from app.database import CompatRow, _needs_returning_id, translate_qmarks_to_percent

    assert translate_qmarks_to_percent("SELECT * FROM laptops WHERE id = ? AND name != 'a?b'") == (
        "SELECT * FROM laptops WHERE id = %s AND name != 'a?b'"
    )
    assert translate_qmarks_to_percent("SELECT '100%'") == "SELECT '100%%'"
    assert _needs_returning_id("INSERT INTO laptops (name) VALUES (?)") is True
    assert _needs_returning_id("INSERT INTO settings (key, value) VALUES (?, ?)") is False
    assert _needs_returning_id("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO NOTHING") is False

    row = CompatRow({"id": 7, "name": "ThinkPad"})
    assert row["id"] == 7
    assert row[0] == 7
    assert row[1] == "ThinkPad"


def test_bootstrap_and_auto_sku_collision_handling(client):
    tc, _ = client

    # Initial bootstrap returns all top-level collections in one call
    boot = tc.get("/api/bootstrap")
    assert boot.status_code == 200
    payload = boot.json()
    assert set(payload.keys()) == {
        "dashboard",
        "laptops",
        "groups",
        "templates",
        "schedule",
        "history",
        "settings",
    }
    assert payload["dashboard"]["total_laptops"] == 0
    assert len(payload["templates"]) == 4

    # First laptop with auto_sku gets LT-001
    r1 = tc.post(
        "/api/laptops",
        json={"sku": "LT-001", "auto_sku": True, "name": "ThinkPad T14", "price_vnd": 11500000},
    )
    assert r1.status_code == 201
    assert r1.json()["sku"] == "LT-001"

    # Submitting stale LT-001 again with auto_sku=True auto-increments instead of 400
    r2 = tc.post(
        "/api/laptops",
        json={"sku": "LT-001", "auto_sku": True, "name": "ThinkPad T14 Gen 2", "price_vnd": 12500000},
    )
    assert r2.status_code == 201
    assert r2.json()["sku"] == "LT-002"

    # Manual duplicate SKU without auto_sku still rejects cleanly with 400
    r3 = tc.post(
        "/api/laptops",
        json={"sku": "LT-001", "auto_sku": False, "name": "Manual Dup", "price_vnd": 9000000},
    )
    assert r3.status_code == 400

    # Bootstrap reflects both created laptops
    boot2 = tc.get("/api/bootstrap").json()
    assert boot2["dashboard"]["total_laptops"] == 2
    assert len(boot2["laptops"]) == 2


def test_auth_status_bootstrap_and_photo_cache_parity(anon_client):
    tc, _ = anon_client

    # Unauthenticated auth status never includes bootstrap even with ?bootstrap=1
    st_anon = tc.get("/api/auth/status?bootstrap=1").json()
    assert st_anon["authenticated"] is False
    assert "bootstrap" not in st_anon

    reg = tc.post(
        "/api/auth/register",
        json={"username": "shop", "password": "secret123", "display_name": "Shop"},
    )
    assert reg.status_code == 201

    assert tc.post("/api/demo/seed").status_code == 200
    up = tc.post(
        "/api/laptops/upload-images",
        data={"laptop_id": "1"},
        files={"files": ("test.jpg", b"\xff\xd8\xff\xe0test", "image/jpeg")},
    )
    assert up.status_code == 200
    photo_id = up.json()["cloud_photos"][0]["id"]
    photo_res = tc.get(f"/api/photos/{photo_id}")
    assert photo_res.status_code == 200
    assert "max-age=86400" in photo_res.headers.get("cache-control", "")

    st_auth = tc.get("/api/auth/status?bootstrap=1")
    assert st_auth.status_code == 200
    st_json = st_auth.json()
    assert st_json["authenticated"] is True
    assert "bootstrap" in st_json
    boot = st_json["bootstrap"]

    assert boot["laptops"] == tc.get("/api/laptops").json()
    assert boot["templates"] == tc.get("/api/templates").json()
    assert boot["schedule"] == tc.get("/api/schedule?status=all").json()
    assert boot["history"] == tc.get("/api/history?limit=80").json()
    assert boot["settings"] == tc.get("/api/settings").json()
    dash = tc.get("/api/dashboard").json()
    assert boot["dashboard"]["total_laptops"] == dash["total_laptops"]
    assert boot["dashboard"]["available_laptops"] == dash["available_laptops"]
    assert boot["dashboard"]["pending_count"] == dash["pending_count"]
    assert boot["dashboard"]["posted_today"] == dash["posted_today"]


def test_execute_batch_selects_postgres_nextset():
    from app.database import CompatConnection, execute_batch_selects

    class _FakePgCursor:
        def __init__(self) -> None:
            self.executed: list[str] = []
            self._sets = [[{"a": 1}], [{"b": 2}, {"b": 3}]]
            self._idx = 0

        def execute(self, sql: str) -> None:
            self.executed.append(sql)

        def fetchall(self):
            return self._sets[self._idx]

        def nextset(self) -> bool:
            if self._idx + 1 < len(self._sets):
                self._idx += 1
                return True
            return False

    class _FakePgRawConn:
        def __init__(self) -> None:
            self.cur = _FakePgCursor()

        def cursor(self):
            return self.cur

    raw = _FakePgRawConn()
    conn = CompatConnection(raw, is_postgres=True)
    res = execute_batch_selects(conn, ["SELECT 1 AS a", "SELECT 2 AS b;"])
    assert len(raw.cur.executed) == 1
    assert "SELECT 1 AS a;\nSELECT 2 AS b" == raw.cur.executed[0]
    assert len(res) == 2
    assert res[0][0]["a"] == 1
    assert len(res[1]) == 2



