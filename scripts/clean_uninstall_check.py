"""Report what an uninstall of doc-control left behind (PACKAGE T13). Report-only: deletes nothing.

Usage::

    python scripts/clean_uninstall_check.py

Run it after uninstalling the installer and removing the Claude Desktop extension. It lists the
install folder, the user ``PATH`` entry, the extension folder and its settings file, the
``extensions-installations.json`` entry, ``doc-control`` entries in ``claude_desktop_config.json``
(also for the Microsoft Store build under ``%LOCALAPPDATA%\\Packages\\Claude_*``) and the
``%APPDATA%\\doc-control`` store, then prints ``uninstall_leftovers == N``. Per-document
``.doc-control/`` folders are named as a note and never searched.
Exit 0 always. Standard library only.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

EXTENSION_ID = "local.mcpb.nuncaeslupus.doc-control"
CONFIG_NAME = "claude_desktop_config.json"
INSTALLATIONS = "extensions-installations.json"


def _claude_dirs(env: Mapping[str, str]) -> list[Path]:
    dirs: list[Path] = []
    if env.get("APPDATA"):
        dirs.append(Path(env["APPDATA"]) / "Claude")
    if env.get("LOCALAPPDATA"):
        packages = Path(env["LOCALAPPDATA"]) / "Packages"
        if packages.is_dir():
            dirs += [
                p / "LocalCache" / "Roaming" / "Claude" for p in sorted(packages.glob("Claude_*"))
            ]
    return dirs


def _text(path: Path) -> str:
    try:
        return path.read_text("utf-8")
    except (OSError, UnicodeError):
        return ""


def _config_entries(path: Path) -> list[str]:
    try:
        servers = json.loads(_text(path)).get("mcpServers")
    except (ValueError, AttributeError):
        return []
    if not isinstance(servers, dict):
        return []
    return [
        n
        for n, s in servers.items()
        if "doc-control" in n.lower() or "doc-control" in json.dumps(s).lower()
    ]


def leftovers(env: Mapping[str, str], user_path: str) -> list[str]:
    found: list[str] = []
    local = env.get("LOCALAPPDATA")
    if local:
        install = Path(local) / "Programs" / "doc-control"
        if install.exists():
            found.append(f"install folder: {install}")
        norm = str(install).lower().rstrip("\\/")
        if any(
            p.strip().strip('"').lower().rstrip("\\/") == norm
            for p in user_path.split(os.pathsep)
            if p.strip()
        ):
            found.append(f"user PATH entry: {install}")
    if env.get("APPDATA") and (Path(env["APPDATA"]) / "doc-control").exists():
        found.append(f"app-data store: {Path(env['APPDATA']) / 'doc-control'}")
    for claude in _claude_dirs(env):
        for path in (
            claude / "Claude Extensions" / EXTENSION_ID,
            claude / "Claude Extensions Settings" / f"{EXTENSION_ID}.json",
        ):
            if path.exists():
                found.append(f"extension: {path}")
        installations = claude / INSTALLATIONS
        if EXTENSION_ID in _text(installations):
            found.append(f"extension entry in {installations}")
        config = claude / CONFIG_NAME
        found += [f"config entry '{name}' in {config}" for name in _config_entries(config)]
    return found


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    user_path: str | None = None,
) -> int:
    env = os.environ if env is None else env
    if user_path is None:
        user_path = env.get("PATH", "")
        if sys.platform == "win32":
            import winreg

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                    user_path = str(winreg.QueryValueEx(key, "Path")[0])
            except OSError:
                user_path = ""
    found = leftovers(env, user_path)
    for line in found:
        print(line)
    print("note: per-document .doc-control/ folders are yours to keep or delete, not searched.")
    print(f"uninstall_leftovers == {len(found)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
