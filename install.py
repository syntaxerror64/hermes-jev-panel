#!/usr/bin/env python3
"""Install hermes-jev-panel for this machine's Hermes.

Copies the Python half into ~/.hermes/plugins/hermes-jev-panel/ and the desktop
half into the desktop-plugins root the app loads, writes the package marker,
and (optionally) appends the plugin to config.yaml plugins.enabled.

Usage: python3 install.py [--uninstall] [--check]
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

HERMES = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
SRC = Path(__file__).resolve().parent
ID = "hermes-jev-panel"


def plugin_root() -> Path:
    """The root hermes home: agent plugins and desktop halves live app-level, shared by profiles."""
    if HERMES.parent.name == "profiles":
        return HERMES.parent.parent
    return HERMES


def desktop_root() -> Path:
    return plugin_root() / "desktop-plugins" / ID


def agent_dir() -> Path:
    return plugin_root() / "plugins" / ID


def marker(path: Path, plugin_js: Path) -> dict:
    return {"package": ID, "source": str(plugin_js), "sourceMtimeMs": int(plugin_js.stat().st_mtime * 1000)}


def copy_halves() -> None:
    plugin_js = SRC / "desktop" / "plugin.js"
    # agent half (validator + host want a desktop/plugin.js copy beside plugin.yaml too)
    dst_agent = agent_dir()
    (dst_agent / "dashboard").mkdir(parents=True, exist_ok=True)
    (dst_agent / "desktop").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SRC / "plugin.yaml", dst_agent / "plugin.yaml")
    shutil.copy2(SRC / "dashboard" / "manifest.json", dst_agent / "dashboard" / "manifest.json")
    shutil.copy2(SRC / "dashboard" / "plugin_api.py", dst_agent / "dashboard" / "plugin_api.py")
    shutil.copy2(SRC / "desktop" / "plugin.js", dst_agent / "desktop" / "plugin.js")
    # desktop half (the copy the renderer actually loads)
    dst_desktop = desktop_root()
    dst_desktop.mkdir(parents=True, exist_ok=True)
    shutil.copy2(plugin_js, dst_desktop / "plugin.js")
    (dst_desktop / ".hermes-package.json").write_text(json.dumps(marker(dst_desktop, plugin_js), indent=2) + "\n")
    # When installing INTO a profile home, the shell copies the half to the root's
    # desktop-plugins; the marker's source must point where the file now lives.


def sync_marker() -> None:
    """Keep the app-level copy's marker pointing at itself after hand copies."""
    dst_desktop = desktop_root()
    plugin_js = dst_desktop / "plugin.js"
    if plugin_js.is_file():
        (dst_desktop / ".hermes-package.json").write_text(json.dumps(marker(dst_desktop, plugin_js), indent=2) + "\n")


def enable_in_config() -> None:
    cfg = HERMES / "config.yaml"
    if not cfg.is_file():
        return
    text = cfg.read_text(encoding="utf-8")
    if ID in text:
        return
    if "plugins:\n  enabled:" in text:
        text = text.replace("plugins:\n  enabled:", f"plugins:\n  enabled:\n    - {ID}", 1)
        cfg.write_text(text, encoding="utf-8")
        print(f"  added {ID} to plugins.enabled in {cfg}")
    else:
        print(f"  ! add '{ID}' under plugins: enabled: in {cfg} by hand (no plugins.enabled block found)")


def uninstall() -> None:
    for d in (agent_dir(), desktop_root()):
        if d.is_dir():
            shutil.rmtree(d)
            print(f"removed {d}")


def main() -> int:
    if "--uninstall" in sys.argv:
        uninstall()
        return 0
    if not (SRC / "dashboard" / "plugin_api.py").is_file() or not (SRC / "desktop" / "plugin.js").is_file():
        print("source halves missing; run from the repo root")
        return 1
    if "--check" in sys.argv:
        print(f"would install: agent half -> {agent_dir()}")
        print(f"               desktop half -> {desktop_root()}")
        return 0
    copy_halves()
    sync_marker()
    print(f"installed: {agent_dir()}")
    print(f"           {desktop_root()}")
    enable_in_config()
    print('done — in the desktop app run ⌘K → "Reload desktop plugins", then flip the plugin on in Settings → Plugins if it stays off.')
    return 0


if __name__ == "__main__":
    sys.exit(main())
