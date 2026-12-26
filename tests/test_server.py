"""
Tests for the web server, with a stand-in engine: no API key, no network.
"""

import json

import pytest
from fastapi.testclient import TestClient

import config
import server
from analytics import Analytics


class FakeCollection:
    def count(self):
        return 3

    def get(self, include=None):
        return {"metadatas": [{"source": "guide.md"}, {"source": "guide.md"}]}


class FakeEngine:
    collection = FakeCollection()

    def stream_answer(self, query, history=None):
        found = "refund" in query.lower()
        yield {
            "type": "sources",
            "sources": [{"source": "guide.md", "chunk_index": 0, "score": 0.8, "text": "secret chunk"}]
            if found
            else [],
        }
        text = "Refunds take 5 days." if found else "I couldn't find that in the information I have."
        yield {"type": "delta", "text": text}
        yield {"type": "done", "answer": text, "answered": found}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "analytics", Analytics(tmp_path / "a.sqlite3"))
    monkeypatch.setattr(server.state, "engine", FakeEngine())
    monkeypatch.setattr(server.state, "loading", False)
    monkeypatch.setattr(server.state, "error", None)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "docs")
    return TestClient(server.app)  # no `with`: the real engine never loads


def events(response):
    return [
        json.loads(line[len("data: "):])
        for line in response.text.split("\n\n")
        if line.startswith("data: ")
    ]


def test_chat_streams_sources_text_and_done(client):
    r = client.post("/api/chat", json={"message": "What is the refund policy?"})
    assert r.status_code == 200
    evs = events(r)
    assert evs[0] == {"type": "sources", "sources": ["guide.md"]}
    assert "".join(e["text"] for e in evs if e["type"] == "delta") == "Refunds take 5 days."
    assert evs[-1] == {"type": "done", "answered": True}


def test_chunk_text_never_reaches_the_browser(client):
    r = client.post("/api/chat", json={"message": "refund?"})
    assert "secret chunk" not in r.text


def test_questions_are_logged_for_the_usage_report(client):
    client.post("/api/chat", json={"message": "refund?"})
    client.post("/api/chat", json={"message": "Do you sell cars?"})
    s = server.analytics.summary()
    assert s["total_questions"] == 2
    assert s["answered"] == 1
    assert s["unanswered_questions"][0]["question"] == "Do you sell cars?"


def test_per_visitor_daily_limit(client, monkeypatch):
    monkeypatch.setattr(config, "MAX_QUESTIONS_PER_IP", 2)
    for _ in range(2):
        assert client.post("/api/chat", json={"message": "refund?"}).status_code == 200
    r = client.post("/api/chat", json={"message": "refund?"})
    assert r.status_code == 429


def test_daily_cap_for_the_whole_bot(client, monkeypatch):
    monkeypatch.setattr(config, "DAILY_QUESTION_CAP", 1)
    client.post("/api/chat", json={"message": "refund?"}, headers={"x-forwarded-for": "1.1.1.1"})
    r = client.post("/api/chat", json={"message": "refund?"}, headers={"x-forwarded-for": "2.2.2.2"})
    assert r.status_code == 429


def test_overlong_and_blank_questions_are_rejected(client):
    assert client.post("/api/chat", json={"message": "x" * (config.MAX_QUESTION_CHARS + 1)}).status_code == 400
    assert client.post("/api/chat", json={"message": "   "}).status_code == 400


def test_chat_while_starting_up_returns_503(client, monkeypatch):
    monkeypatch.setattr(server.state, "engine", None)
    monkeypatch.setattr(server.state, "loading", True)
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 503


def test_engine_errors_do_not_leak_details(client, monkeypatch):
    class Broken(FakeEngine):
        def stream_answer(self, query, history=None):
            raise RuntimeError("Incorrect API key provided: sk-abc123")
            yield  # pragma: no cover

    monkeypatch.setattr(server.state, "engine", Broken())
    r = client.post("/api/chat", json={"message": "refund?"})
    assert "sk-abc123" not in r.text
    assert events(r)[-1]["type"] == "error"


def test_pages_and_config_are_served(client):
    assert client.get("/").status_code == 200
    assert "kbWidget" in client.get("/widget.js").text
    assert client.get("/admin").status_code == 200
    assert client.get("/api/config").json()["title"] == config.BOT_TITLE
    assert client.get("/api/health").json()["status"] == "ready"


def test_admin_is_disabled_without_a_password(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_PASSWORD", None)
    assert client.get("/api/admin/stats").status_code == 403


def test_admin_rejects_a_wrong_password(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "right")
    r = client.get("/api/admin/stats", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_admin_upload_saves_safely_and_reindexes(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "right")
    monkeypatch.setattr(server, "_reindex", lambda: 7)
    auth = {"Authorization": "Bearer right"}
    r = client.post(
        "/api/admin/documents",
        headers=auth,
        files=[("files", ("../../evil.md", b"# FAQ\n\nWe ship worldwide.", "text/markdown"))],
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"saved": ["evil.md"], "chunks": 7}
    assert (config.DATA_DIR / "evil.md").is_file()  # stayed inside the documents folder


def test_admin_upload_rejects_unsupported_types(client, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "right")
    r = client.post(
        "/api/admin/documents",
        headers={"Authorization": "Bearer right"},
        files=[("files", ("run.exe", b"MZ", "application/octet-stream"))],
    )
    assert r.status_code == 400


def test_greetings_are_not_counted_as_questions(client, monkeypatch):
    class Greeter(FakeEngine):
        def stream_answer(self, query, history=None):
            yield {"type": "sources", "sources": []}
            yield {"type": "delta", "text": "Hi!"}
            yield {"type": "done", "answer": "Hi!", "answered": True, "small_talk": True}

    monkeypatch.setattr(server.state, "engine", Greeter())
    client.post("/api/chat", json={"message": "hello"})
    assert server.analytics.summary()["total_questions"] == 0


def test_usage_report_has_one_entry_per_day(client):
    client.post("/api/chat", json={"message": "refund?"})
    per_day = server.analytics.summary(days=7)["per_day"]
    assert len(per_day) == 7
    assert per_day[-1]["questions"] == 1
    assert sum(d["questions"] for d in per_day) == 1
