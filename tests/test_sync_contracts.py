"""Offline provider-contract tests for explicit external synchronization."""
from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import requests

from smartlit.config import FeishuSyncConfig, NotionSyncConfig, SmartLitConfig, WebhookConfig
from smartlit.models import LiteratureRecord, ProcessingStatus
from smartlit.sync import SyncManager
from smartlit.sync.feishu_sync import FeishuSync
from smartlit.sync.notion_sync import NotionSync
from smartlit.sync.webhook import WebhookNotifier


@pytest.fixture()
def paper():
    return LiteratureRecord(
        file_id="local-alpha",
        original_path=Path("/private/Alpha.pdf"),
        file_hash="synth-alpha",
        status=ProcessingStatus.COMPLETED,
        title="论文 α",
        authors=["李明", "Researcher B"],
        year=2026,
        doi="10.0000/example",
        category="Energy",
    )


@pytest.fixture(autouse=True)
def no_unmocked_requests(monkeypatch):
    def deny(*_args, **_kwargs):
        pytest.fail("Missing mock provider response; no external requests permitted")

    monkeypatch.setattr(requests.sessions.Session, "send", deny)
    monkeypatch.setattr("smartlit.sync.notion_sync._RATE_LIMIT_DELAY", 0)
    monkeypatch.setattr("smartlit.sync.feishu_sync._RATE_LIMIT_DELAY", 0)


@pytest.fixture()
def http(monkeypatch):
    def setup(contract):
        calls = []

        def dispatch(_session, request, **options):
            assert options.get("timeout") is not None
            # Observe the actual requests.PreparedRequest without sending a packet.
            received = (request.method, urlsplit(request.url).path, request.headers, request.body)
            calls.append(received)
            status, payload = contract(*received)
            response = requests.Response()
            response.status_code = status
            response._content = json.dumps(payload).encode("utf-8")
            response.headers["Content-Type"] = "application/json"
            response.request = request
            return response

        monkeypatch.setattr(requests.sessions.Session, "send", dispatch)
        return calls
    return setup


def test_notion_create_then_update_same_file_without_local_path(paper, http):
    db = "/v1/databases/fixture-db"
    rows = {}

    def contract(method, path, headers, raw):
        assert headers["Authorization"] == "Bearer dummy-notion-token"
        assert headers["Notion-Version"] == "2022-06-28"
        body = json.loads(raw) if raw else None
        if (method, path) == ("GET", db):
            return 200, {"title": []}
        if (method, path) == ("POST", db + "/query"):
            assert body["filter"] == {"property": "file_id", "rich_text": {"equals": "local-alpha"}}
            return 200, {"results": [{"id": "notion-page"}] if rows else [], "has_more": False}
        if (method, path) == ("POST", "/v1/pages"):
            assert body["parent"] == {"database_id": "fixture-db"}
        else:
            assert (method, path) == ("PATCH", "/v1/pages/notion-page")
        assert "/private/" not in json.dumps(body)
        rows.update(body["properties"])
        return 200, {"id": "notion-page"}

    calls = http(contract)
    adapter = NotionSync(NotionSyncConfig(api_token="dummy-notion-token", database_id="fixture-db"))
    assert adapter.test_connection()["ok"] is True
    assert adapter.sync(paper, {"abstract_zh": "第一次的摘要"}) is True
    assert adapter.sync(paper, {"abstract_zh": "第二次的摘要"}) is True
    assert rows["Abstract"]["rich_text"][0]["text"]["content"] == "第二次的摘要"
    assert [item[0] for item in calls] == ["GET", "POST", "POST", "POST", "PATCH"]


@pytest.mark.parametrize("status,payload", [
    (429, {"error": "try later"}),
    (200, {"object": "error"}),
    (200, {"results": [{"id": "one"}, {"id": "two"}]}),
])
def test_notion_failed_or_ambiguous_lookup_never_creates(paper, http, status, payload):
    def contract(method, path, _headers, _raw):
        return (status, payload) if path.endswith("/query") else (200, {"id": "unwanted"})

    calls = http(contract)
    adapter = NotionSync(NotionSyncConfig(api_token="dummy-token", database_id="fixture-db"))
    assert adapter.sync(paper) is False
    assert [(method, path) for method, path, *_ in calls] == [("POST", "/v1/databases/fixture-db/query")]


def test_feishu_base_create_update_skip_and_fail_closed(paper, http):
    rows = {}
    updates = []
    state = {"fail_lookup": False}
    token = "/open-apis/auth/v3/tenant_access_token/internal"
    base = "/open-apis/bitable/v1/apps/base-token/tables/synthetic-table/records"

    def contract(method, path, headers, raw):
        body = json.loads(raw)
        if path == token:
            assert body == {"app_id": "dummy-app", "app_secret": "dummy-secret"}
            return 200, {"code": 0, "tenant_access_token": "dummy-tenant", "expire": 7200}
        assert headers["Authorization"] == "Bearer dummy-tenant"
        if (method, path) == ("POST", base + "/search"):
            assert body["filter"]["conditions"][0] == {
                "field_name": "SmartLit ID", "operator": "is", "value": ["local-alpha"],
            }
            if state["fail_lookup"]:
                return 200, {"code": 1254302, "msg": "lookup forbidden"}
            return 200, {"code": 0, "data": {"items": [{"record_id": "row-1"}] if rows else []}}
        if (method, path) == ("POST", base):
            assert not rows, "Duplicate create"
        else:
            assert (method, path) == ("PUT", base + "/row-1")
        rows.update(body["fields"])
        updates.append(method)
        return 200, {"code": 0, "data": {"record": {"record_id": "row-1"}}}

    calls = http(contract)
    cfg = FeishuSyncConfig(app_id="dummy-app", app_secret="dummy-secret",
                           bitable_app_token="base-token", bitable_table_id="synthetic-table",
                           conflict_resolution="overwrite")
    cfg.bitable_field_map["file_id"] = "SmartLit ID"
    adapter = FeishuSync(cfg)
    assert adapter.sync(paper, {"abstract_zh": "第一次的摘要"}) is True
    assert adapter.sync(paper, {"abstract_zh": "第二次的摘要"}) is True
    assert rows["摘要"] == "第二次的摘要" and rows["SmartLit ID"] == "local-alpha"
    assert updates == ["POST", "PUT"]
    cfg.conflict_resolution = "skip"
    assert adapter.sync(paper, {"abstract_zh": "不得重复写"}) is True
    assert updates == ["POST", "PUT"]
    state["fail_lookup"] = True
    assert adapter.sync(paper) is False and updates == ["POST", "PUT"]
    assert sum(path == token for _, path, *_ in calls) == 1
    assert adapter.get_status()["error_count"] == 1


@pytest.mark.parametrize("allow_update", [True, False])
def test_feishu_document_create_content_and_update_only_own_block(paper, http, allow_update):
    base = "/open-apis/docx/v1/documents"
    docs = {}
    edits = []

    def contract(method, path, headers, raw):
        body = json.loads(raw) if raw else None
        if path.endswith("/tenant_access_token/internal"):
            return 200, {"code": 0, "tenant_access_token": "dummy-tenant"}
        assert headers["Authorization"] == "Bearer dummy-tenant"
        if (method, path) == ("POST", base):
            assert body == {"title": paper.title}
            return 200, {"code": 0, "data": {"document": {"document_id": "doc-1"}}}
        if (method, path) == ("POST", base + "/doc-1/blocks/doc-1/children"):
            assert body["index"] == 0 and len(body["children"]) == 1
            block = body["children"][0]
            assert block["block_type"] == 2
            docs["block"] = {"block_id": "managed-block", **block}
            return 200, {"code": 0, "data": {"children": [docs["block"]]}}
        if (method, path) == ("GET", base + "/doc-1/blocks/doc-1/children"):
            return 200, {"code": 0, "data": {"items": [
                {"block_id": "another-block", "block_type": 2, "text": {"elements": [{"text_run": {"content": "Owner's text"}}]}},
                *([docs["block"]] if allow_update else []),
            ], "has_more": False}}
        assert (method, path) == ("PATCH", base + "/doc-1/blocks/managed-block")
        edits.append(body["update_text_elements"]["elements"])
        return 200, {"code": 0, "data": {"block": docs["block"]}}

    calls = http(contract)
    cfg = FeishuSyncConfig(app_id="dummy-app", app_secret="dummy-secret")
    adapter = FeishuSync(cfg)
    assert adapter.sync(paper, {"abstract_zh": "原始摘要"}) is True
    created = "".join(item["text_run"]["content"] for item in docs["block"]["text"]["elements"])
    assert "原始摘要" in created and "local-alpha" in created
    cfg.doc_token = "doc-1"
    cfg.conflict_resolution = "overwrite"
    assert adapter.sync(paper, {"abstract_zh": "更新摘要"}) is allow_update
    if allow_update:
        assert "更新摘要" in "".join(item["text_run"]["content"] for item in edits[0])
    else:
        assert not edits
        assert calls[-1][0] == "GET"


def test_target_selection_and_redacted_configuration_do_not_send_ping(paper, monkeypatch, http):
    cfg = SmartLitConfig()
    cfg.notion_sync.enabled = True
    cfg.notion_sync.api_token = "dummy-notion-secret"
    cfg.notion_sync.database_id = "fixture-db"
    cfg.feishu_sync.enabled = True
    cfg.feishu_sync.app_id = "dummy-app-id"
    cfg.feishu_sync.app_secret = "dummy-app-secret"
    cfg.feishu_sync.bitable_app_token = "unset-pair"
    cfg.webhook.enabled = True
    cfg.webhook.urls = ["https://fixture.invalid/hidden-identifier"]
    cfg.webhook.secret = "dummy-webhook-secret"
    monkeypatch.delenv(cfg.feishu_sync.app_secret_env, raising=False)

    def contract(method, path, _headers, _raw):
        assert (method, path) == ("POST", "/hidden-identifier")
        return 200, {}

    calls = http(contract)
    manager = SyncManager(cfg)
    status = manager.get_status()
    assert status["notion"]["configured"] is True and status["notion"].get("connected") is not True
    assert status["feishu"]["configured"] is False
    assert manager.test_connections(["webhook"])["webhook"]["scope"] == "configuration_only"
    assert not calls
    with pytest.raises(ValueError, match="target"):
        manager.sync_record(paper, targets=["webhook", "unknown"])
    assert not calls
    assert manager.sync_record(paper, targets=["webhook"]) == {"webhook": True}
    assert len(calls) == 1
    assert manager.test_connections(["feishu"])["feishu"]["ok"] is False
    assert len(calls) == 1
    assert "dummy" not in json.dumps(status) and "hidden-identifier" not in json.dumps(status)


def test_webhook_signs_exact_utf8_for_ping_and_notification_and_reports_partial(paper, http, monkeypatch):
    secret = "dummy-测试"
    seen = {}

    def contract(method, path, headers, raw):
        assert method == "POST" and isinstance(raw, bytes)
        expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        assert hmac.compare_digest(headers["X-SmartLit-Signature"], expected)
        payload = json.loads(raw.decode("utf-8"))
        seen.setdefault(path, []).append(payload)
        if payload["event"] != "ping":
            assert payload["record"]["title"] == "论文 α"
            assert payload["extracted"]["abstract"] == "测试中文摘要"
        return (204 if path == "/accepted" else 401), {}

    calls = http(contract)
    monkeypatch.setattr("smartlit.sync.webhook.time.sleep", lambda _: None)
    cfg = WebhookConfig(enabled=True, urls=["https://fixture.invalid/accepted", "https://fixture.invalid/private-url-token"], secret=secret)
    notifier = WebhookNotifier(cfg)
    assert notifier.notify("completed", paper, {"abstract_zh": "测试中文摘要"}) is False
    state = notifier.get_stats()
    assert state == {"sent": 1, "failed": 1}  # 401 must not be retried.
    state = notifier.test_connection()
    assert state["ok"] is False and "private-url-token" not in json.dumps(state)
    assert len(calls) == 4
    assert all([item["event"] for item in values] == ["completed", "ping"] for values in seen.values())
