"""Jev Panel — local statistics and settings for the hermes-jev plugin.

FastAPI router mounted at /api/plugins/hermes-jev-panel/ by the Hermes plugin
host (module must export `router`). Reads only files hermes-jev already wrote
locally: ~/.hermes/logs/jev-decisions.jsonl (decisions, no prompt text) and
~/.hermes/jev/state.json (feature switches). Writes only the switches file.
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

router = APIRouter()

MAX_LINES = 200_000  # read cap; the decisions log is append-only


def hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")


def plugin_root(hermes_home_path: Path) -> Path:
    """hermes-jev's shared root: the hermes home that is not a profile home."""
    if hermes_home_path.parent.name == "profiles":
        return hermes_home_path.parent.parent
    return hermes_home_path


def decisions_log(profile: str | None = None) -> List[Dict[str, Any]]:
    """Decision entries, newest last. Only hermes-jev's own log; never prompt text."""
    paths: List[Path] = []
    root = plugin_root(hermes_home())
    paths.append(root / "logs" / "jev-decisions.jsonl")
    profiles_dir = root / "profiles"
    if profiles_dir.is_dir():
        for p in sorted(profiles_dir.iterdir()):
            if p.is_dir():
                paths.append(p / "logs" / "jev-decisions.jsonl")
    entries: List[Dict[str, Any]] = []
    seen: set[int] = set()
    for path in paths:
        if not path.is_file():
            continue
        try:
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()[-MAX_LINES:]
        except OSError:
            continue
        for line in lines:
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue
            key = (entry.get("ts"), entry.get("profile"), entry.get("kind"), json.dumps(entry, sort_keys=True)[:256])
            h = hash(key)
            if h in seen:
                continue
            seen.add(h)
            entries.append(entry)
    entries.sort(key=lambda e: e.get("ts") or 0)
    if profile:
        entries = [e for e in entries if e.get("profile") == profile]
    return entries


def state_paths() -> Dict[Path, Dict[str, Any]]:
    """Shared state overridden by the profile's own — same precedence hermes-jev uses."""
    home = hermes_home()
    root = plugin_root(home)
    out: Dict[Path, Dict[str, Any]] = {}
    for base, shared in ((root, True), (home, False)):
        path = base / "jev" / "state.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, json.JSONDecodeError):
            data = {}
        out[path] = data if isinstance(data, dict) else {}
    return out


def merged_state() -> Dict[str, Any]:
    merged: Dict[str, Any] = {}
    for data in state_paths().values():
        merged.update(data)
    return merged


def write_state(name: str, value: str) -> Dict[str, Any]:
    """Write the switch into the profile's own state file when running under a
    profile, else the shared one — the same file /jev writes."""
    home = hermes_home()
    target = home / "jev" / "state.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data[name] = value
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return merged_state()


class SwitchIn(BaseModel):
    name: str
    value: str

ALLOWED_SWITCHES = {"routing": {"off", "shadow", "on"}, "skills": {"off", "on"},
                    "notice": {"off", "on"}, "screen": {"off", "shadow", "on"}}


def _window(entries: List[Dict[str, Any]], hours: float) -> List[Dict[str, Any]]:
    import time
    cutoff = time.time() - hours * 3600
    return [e for e in entries if (e.get("ts") or 0) >= cutoff]


def aggregate(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Everything the panel charts, computed in one pass. No prompt text exists here."""
    import time
    now = time.time()
    kinds: Counter[str] = Counter()
    latencies: List[float] = []
    routed_from: Counter[str] = Counter()
    routed_to: Counter[str] = Counter()
    applied = 0
    route_decisions = 0
    screened_flagged = 0
    screened_total = 0
    per_day: Counter[str] = Counter()
    errors = 0
    for e in entries:
        kind = str(e.get("kind") or "other")
        kinds[kind] += 1
        if isinstance(e.get("latency_ms"), (int, float)):
            latencies.append(float(e["latency_ms"]))
        day = time.strftime("%Y-%m-%d", time.localtime(e.get("ts") or now))
        per_day[day] += 1
        if e.get("status") == "error":
            errors += 1
        if kind == "route":
            route_decisions += 1
            if e.get("routed"):
                applied += 1
            if e.get("from"):
                routed_from[str(e["from"])] += 1
            if e.get("model"):
                routed_to[str(e["model"])] += 1
        if kind == "screen":
            screened_total += 1
            if e.get("flagged"):
                screened_flagged += 1
    latencies.sort()
    def pct(p: float) -> float:
        if not latencies:
            return 0.0
        import math
        # nearest-rank: ceil(p/100 * N) - 1, clamped — p90 of [200,400,600] is 600
        i = max(0, min(len(latencies) - 1, math.ceil(p / 100 * len(latencies)) - 1))
        return round(latencies[i], 1)
    return {
        "total": len(entries),
        "kinds": dict(kinds.most_common()),
        "errors": errors,
        "latency_ms": {"p50": pct(50), "p90": pct(90), "count": len(latencies)},
        "routing": {"decisions": route_decisions, "applied": applied,
                    "from": dict(routed_from.most_common(10)),
                    "to": dict(routed_to.most_common(10))},
        "screen": {"total": screened_total, "flagged": screened_flagged},
        "per_day": dict(sorted(per_day.items())[-30:]),
        "window_hours": None,
    }


@router.get("/stats")
def get_stats(hours: float = 24.0, profile: str | None = None) -> Dict[str, Any]:
    entries = decisions_log(profile)
    windowed = _window(entries, hours) if hours > 0 else entries
    result = aggregate(windowed)
    result["state"] = merged_state()
    result["profiles"] = sorted({str(e.get("profile")) for e in entries if e.get("profile")})
    result["last_ts"] = entries[-1].get("ts") if entries else None
    return result


@router.get("/decisions")
def get_decisions(limit: int = 100, kind: str | None = None, profile: str | None = None) -> Dict[str, Any]:
    entries = decisions_log(profile)
    if kind:
        entries = [e for e in entries if e.get("kind") == kind]
    return {"decisions": entries[-limit:], "total": len(entries)}


@router.get("/state")
def get_state() -> Dict[str, Any]:
    return {"state": merged_state()}


@router.post("/state")
def set_switch(switch: SwitchIn) -> Dict[str, Any]:
    if switch.name not in ALLOWED_SWITCHES:
        raise HTTPException(status_code=422, detail=f"unknown switch {switch.name!r}")
    if switch.value not in ALLOWED_SWITCHES[switch.name]:
        raise HTTPException(status_code=422,
                            detail=f"{switch.name} must be one of {sorted(ALLOWED_SWITCHES[switch.name])}")
    return {"state": write_state(switch.name, switch.value)}


@router.get("/logs")
def get_logs(limit: int = 100) -> Dict[str, Any]:
    """Panel's own diagnostics journal (house convention): loader/runtime errors land here."""
    return {"logs": _JOURNAL[-limit:], "total": len(_JOURNAL)}


_JOURNAL: List[Dict[str, Any]] = []
_JOURNAL_CAP = 100


def journal(kind: str, message: str, **extra: Any) -> None:
    """Ring buffer for the panel's own errors, rendered as the last settings section."""
    import time
    _JOURNAL.append({"ts": time.time(), "kind": kind, "message": message, **extra})
    del _JOURNAL[:-_JOURNAL_CAP]
