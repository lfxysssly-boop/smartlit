from unittest.mock import Mock

from fastapi.testclient import TestClient

from smartlit.api import create_app
from smartlit.config import SmartLitConfig


def test_scheduler_reports_actual_lifecycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = SmartLitConfig()
    cfg.scheduler.enabled = True
    cfg.scheduler.scan_on_startup = True
    pipe = Mock()
    with TestClient(create_app(config=cfg, pipeline=pipe)) as client:
        assert client.get("/api/scheduler/status").json()["running"] is False
        assert client.post("/api/scheduler/start").json()["data"]["status"] == "started"
        active = client.get("/api/scheduler/status").json()
        assert active["running"] and active["total_runs"] == 1
        pipe.run.assert_called_once()
        assert client.post("/api/scheduler/start").json()["data"]["status"] == "already_running"
        assert client.post("/api/scheduler/stop").json()["data"]["status"] == "stopped"
        assert not client.get("/api/scheduler/status").json()["running"]


def test_sync_status_and_explicit_target(tmp_path, monkeypatch):
    from smartlit.sync import SyncManager

    monkeypatch.chdir(tmp_path)
    cfg = SmartLitConfig()
    cfg.obsidian.vault_path = str(tmp_path)
    sync_test = Mock(return_value={"webhook": {"ok": True, "internal": "do not expose"}})
    status = Mock(return_value={"webhook": {"enabled": True, "configured": True, "secret": "do not expose"}})
    monkeypatch.setattr(SyncManager, "test_connections", sync_test)
    monkeypatch.setattr(SyncManager, "get_status", status)
    with TestClient(create_app(config=cfg)) as client:
        visible = client.get("/api/sync/status").json()
        assert visible["webhook"] == {"enabled": True, "configured": True}
        assert visible["obsidian"]["configured"]
        sync_test.assert_not_called()
        assert client.post("/api/sync/test", json={"target": "unknown"}).status_code == 422
        response = client.post("/api/sync/test", json={"target": "webhook"})
        assert response.json()["data"]["ok"] and "internal" not in response.json()["data"]
        sync_test.assert_called_once_with(["webhook"], send_webhook_ping=False)


def test_external_write_requires_one_target_and_record_confirmation(tmp_path, monkeypatch):
    from pathlib import Path
    from smartlit.db import Database
    from smartlit.models import LiteratureRecord, ProcessingStatus
    from smartlit.sync import SyncManager

    monkeypatch.chdir(tmp_path)
    cfg = SmartLitConfig()
    cfg.database.path = str(tmp_path / "papers.sqlite")
    db = Database(cfg.database.path)
    try:
        db.upsert_record(LiteratureRecord(
            file_id="paper", original_path=Path("sample.pdf"), file_hash="hash",
            status=ProcessingStatus.COMPLETED,
        ))
    finally:
        db.close()
    send = Mock(return_value={"notion": True})
    monkeypatch.setattr(SyncManager, "sync_record", send)
    monkeypatch.setattr(SyncManager, "get_status", lambda self: {
        "notion": {"configured": True, "enabled": True},
        "feishu": {"configured": False, "enabled": False},
    })
    with TestClient(create_app(config=cfg)) as client:
        assert client.post("/api/sync/records/paper", json={"target": "notion"}).status_code == 422
        assert client.post("/api/sync/records/paper", json={
            "target": "feishu", "confirm_metadata_send": True,
        }).status_code == 409
        send.assert_not_called()
        result = client.post("/api/sync/records/paper", json={
            "target": "notion", "confirm_metadata_send": True,
        })
        assert result.json()["data"] == {"target": "notion", "synced": True}
        assert send.call_args.args[0].file_id == "paper"
        assert send.call_args.kwargs == {"targets": ["notion"]}
