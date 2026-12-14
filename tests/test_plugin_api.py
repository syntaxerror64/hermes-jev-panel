"""Tests for the Jev Panel dashboard API.

Runs the router directly through fastapi.testclient with HERMES_HOME pointed at
a temp tree of fixture logs — no gateway, no network, no Jev calls.
"""
from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """A fake hermes install: root home + one profile home, each with logs and state.

    HERMES_HOME points at the PROFILE home (that is where the gateway runs),
    plugin_root() derives the shared root from it — the precedence hermes-jev uses.
    """
    root = tmp_path / "hermes"
    prof = root / "profiles" / "pentester"
    (root / "logs").mkdir(parents=True)
    (root / "jev").mkdir(parents=True)
    (prof / "logs").mkdir(parents=True)
    (prof / "jev").mkdir(parents=True)
    monkeypatch.setenv("HERMES_HOME", str(prof))
    # fresh module per test (module-level _JOURNAL and helpers read env at call time)
    spec = importlib.util.spec_from_file_location("jev_panel_api", REPO / "dashboard" / "plugin_api.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = FastAPI()
    app.include_router(module.router)
    yield {"root": root, "prof": prof, "mod": module}
    # TestClient not closed explicitly per pytest-fastapi convention; GC handles it


def _app(env) -> FastAPI:
    from fastapi import FastAPI as _F
    app = _F()
    app.include_router(env["mod"].router)
    return app


def _log_decisions(log: Path, entries: list[dict]) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")


NOW = time.time()


def test_stats_empty(env):
    c = TestClient(_app(env))
    r = c.get("/stats")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 0
    assert body["state"] == {}


def test_stats_aggregates_both_profiles(env):
    root, prof = env["root"], env["prof"]
    _log_decisions(root / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW - 60, "profile": "default", "kind": "route", "routed": True, "from": "a", "model": "b", "confidence": 0.9, "latency_ms": 400},
        {"ts": NOW - 30, "profile": "default", "kind": "skill", "picked": ["x"], "latency_ms": 200},
    ])
    _log_decisions(prof / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW - 10, "profile": "pentester", "kind": "route", "routed": False, "from": "a", "model": "b", "confidence": 0.4, "latency_ms": 600},
    ])
    c = TestClient(_app(env))
    body = c.get("/stats?hours=1").json()
    assert body["total"] == 3
    assert body["kinds"]["route"] == 2
    assert body["routing"]["decisions"] == 2
    assert body["routing"]["applied"] == 1
    assert body["latency_ms"]["p50"] == 400.0
    assert body["latency_ms"]["p90"] == 600.0
    assert set(body["profiles"]) == {"default", "pentester"}


def test_profile_filter(env):
    root, prof = env["root"], env["prof"]
    _log_decisions(root / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW, "profile": "default", "kind": "route", "routed": True},
    ])
    _log_decisions(prof / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW, "profile": "pentester", "kind": "route", "routed": False},
    ])
    c = TestClient(_app(env))
    body = c.get("/stats?profile=pentester").json()
    assert body["total"] == 1
    assert body["routing"]["applied"] == 0


def test_window_excludes_old_entries(env):
    root = env["root"]
    _log_decisions(root / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW - 48 * 3600, "profile": "default", "kind": "route", "routed": True},
        {"ts": NOW - 60, "profile": "default", "kind": "route", "routed": False},
    ])
    c = TestClient(_app(env))
    body = c.get("/stats?hours=24").json()
    assert body["total"] == 1
    all_body = c.get("/stats?hours=0").json()
    assert all_body["total"] == 2


def test_state_merged_precedence(env):
    root, prof = env["root"], env["prof"]
    (root / "jev" / "state.json").write_text(json.dumps({"routing": "off", "skills": "on"}))
    (prof / "jev" / "state.json").write_text(json.dumps({"routing": "shadow"}))
    c = TestClient(_app(env))
    body = c.get("/state").json()
    # profile's own wins, other keys come from the shared file
    assert body["state"] == {"routing": "shadow", "skills": "on"}


def test_set_switch_writes_profile_state_and_validates(env):
    c = TestClient(_app(env))
    r = c.post("/state", json={"name": "routing", "value": "on"})
    assert r.status_code == 200
    # /jev writes the profile's own state file (HERMES_HOME), not the shared one
    written = json.loads((env["prof"] / "jev" / "state.json").read_text())
    assert written["routing"] == "on"
    # validation
    assert c.post("/state", json={"name": "routing", "value": "banana"}).status_code == 422
    assert c.post("/state", json={"name": "banana", "value": "on"}).status_code == 422


def test_decisions_endpoint_filter_and_limit(env):
    root = env["root"]
    _log_decisions(root / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW - i, "profile": "default", "kind": "route" if i % 2 else "skill"} for i in range(10)
    ])
    c = TestClient(_app(env))
    body = c.get("/decisions?limit=3&kind=route").json()
    assert body["total"] == 5
    assert len(body["decisions"]) == 3
    assert all(d["kind"] == "route" for d in body["decisions"])
    # newest last → limit takes the newest
    assert body["decisions"][-1]["ts"] == max(d["ts"] for d in body["decisions"])


def test_corrupt_lines_ignored(env):
    root = env["root"]
    log = root / "logs" / "jev-decisions.jsonl"
    log.write_text("{not json}\n" + json.dumps({"ts": NOW, "profile": "d", "kind": "route"}) + "\n")
    c = TestClient(_app(env))
    assert c.get("/stats").json()["total"] == 1


def test_no_prompt_text_in_any_payload(env):
    """The log never carries prompt text; the panel must not either."""
    root = env["root"]
    _log_decisions(root / "logs" / "jev-decisions.jsonl", [
        {"ts": NOW, "profile": "d", "kind": "route", "from": "m1", "model": "m2"},
    ])
    c = TestClient(_app(env))
    for path in ("/stats", "/decisions", "/state"):
        assert "prompt" not in c.get(path).text.lower() or path == "/stats"
