"""Print client-specific MCP configuration, or optionally merge it into an explicitly selected JSON file."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CLIENTS = (
    "codex",
    "claude-code",
    "claude-desktop",
    "cursor",
    "vscode",
    "gemini",
    "windsurf",
    "cline",
    "roo",
    "generic",
)
SERVER = "ui-motion"
VENV_PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
SERVER_PATH = ROOT / "server.py"


def command():
    launcher = os.environ.get("UI_MOTION_LAUNCHER")
    if launcher:
        return os.environ["UI_MOTION_BASE_PYTHON"], ["-I", launcher, "serve"]
    if __package__:
        return sys.executable, ["-I", "-m", "ui_motion_mcp.server"]
    return str(VENV_PY), [str(SERVER_PATH)]


def render(client, roots=None):
    py, arguments = command()
    env = (
        {"UI_MOTION_ALLOWED_ROOTS": os.pathsep.join(str(Path(p).expanduser().resolve()) for p in roots)}
        if roots
        else {}
    )
    definition = {"command": py, "args": arguments}
    if env:
        definition["env"] = env
    if client == "codex":
        text = "[mcp_servers.ui-motion]\n"
        text += f"command = {json.dumps(py, ensure_ascii=False)}\nargs = {json.dumps(arguments, ensure_ascii=False)}\n"
        text += "tool_timeout_sec = 180\n"
        if env:
            text += (
                "[mcp_servers.ui-motion.env]\nUI_MOTION_ALLOWED_ROOTS = "
                + json.dumps(env["UI_MOTION_ALLOWED_ROOTS"], ensure_ascii=False)
                + "\n"
            )
        return text
    if client == "vscode":
        definition["type"] = "stdio"
        return {"servers": {SERVER: definition}}
    return {"mcpServers": {SERVER: definition}}


def instruction(client):
    return {
        "codex": "Use Settings > MCP servers > Add server (STDIO), or merge the TOML below into ~/.codex/config.toml. Restart and verify /mcp.",
        "claude-code": "For user scope use the printed CLI command, or register via your Claude Code MCP configuration.",
        "claude-desktop": "Settings > Developer > Edit Config. Merge the mcpServers entry into claude_desktop_config.json, then fully restart.",
        "cursor": "Open Cursor MCP settings or ~/.cursor/mcp.json; merge the mcpServers entry.",
        "vscode": "In VS Code Copilot, open the MCP configuration (MCP: Open User Configuration or workspace .vscode/mcp.json) and merge the servers entry.",
        "gemini": "Merge the mcpServers entry into ~/.gemini/settings.json; trust your workspace and reopen Gemini CLI.",
        "windsurf": "Open Windsurf's MCP settings/raw MCP config; merge the mcpServers entry.",
        "cline": "Open Cline MCP server settings/configuration; merge the mcpServers entry without enabling auto-approval.",
        "roo": "Open Roo Code MCP settings or .roo/mcp.json and merge the mcpServers entry.",
        "generic": "Use STDIO with the absolute command and argument below, or merge the mcpServers entry in clients that use that format.",
    }[client]


def pretty_cmd(cmd):
    return subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)


def approved(prompt, yes):
    if yes:
        return True
    if not sys.stdin.isatty():
        print("Interactive approval required, or use --yes explicitly.")
        return False
    try:
        return input(prompt + " [y/N] ").strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False


def merge_json(target: Path, config: dict, yes=False):
    if target.is_symlink():
        raise ValueError("Refusing to modify a symlink; choose the actual config file.")
    target = target.expanduser().absolute()
    if not target.parent.is_dir():
        raise ValueError("Configuration directory does not exist. Open the client's settings first.")
    exists = target.exists()
    original = target.read_bytes() if exists else b"{}"
    try:
        data = json.loads(original)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Not strict JSON (possibly JSONC). Merge the snippet manually.") from exc
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    key = next(iter(config))
    if key in data and not isinstance(data[key], dict):
        raise ValueError(f"Expected an object at {key}.")
    if key in data and SERVER in data[key]:
        if data[key][SERVER] == config[key][SERVER]:
            print("Already configured. No changes needed.")
            return
        raise ValueError(
            "An entry named ui-motion already exists; remove or rename it yourself if appropriate."
        )
    data.setdefault(key, {}).update(config[key])
    print(f"Proposed change: merge only {key}.{SERVER} into {target}")
    print(json.dumps(config, indent=2))
    if exists:
        print("A timestamped backup of the original file will be saved alongside it.")
    if not approved("Write this configuration?", yes):
        print("No settings changed.")
        return
    # Prevent overwriting a concurrent edit.
    if target.exists() != exists or (exists and target.read_bytes() != original):
        raise ValueError("Configuration changed since preview; rerun.")
    if exists:
        backup = target.with_name(
            target.name + ".backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        )
        backup_fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(backup_fd, "wb") as out:
            out.write(original)
        print("Backup:", backup)
    fd, tmp = tempfile.mkstemp(prefix=".ui-motion-", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, indent=2, ensure_ascii=False)
            out.write("\n")
        if exists:
            shutil.copymode(target, tmp)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print("Updated:", target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", choices=CLIENTS, default="generic")
    parser.add_argument(
        "--allow-root", action="append", help="Restrict file access to this directory (repeatable)"
    )
    parser.add_argument(
        "--apply",
        metavar="CONFIG_JSON",
        help="Merge into this explicit strict-JSON file, with approval and backup.",
    )
    parser.add_argument(
        "--yes", action="store_true", help="Explicitly approve the selected JSON config write."
    )
    args = parser.parse_args(argv)
    if not Path(command()[0]).is_file():
        parser.error("Run the installation script first.")
    if args.allow_root:
        for root in args.allow_root:
            if os.pathsep in str(Path(root).expanduser().resolve()):
                parser.error(f"Allow-root cannot contain {os.pathsep!r}")
            if not Path(root).expanduser().is_dir():
                parser.error(f"Allow-root must be an existing directory: {root}")
    config = render(args.client, args.allow_root)
    if os.environ.get("UI_MOTION_LAUNCHER"):
        print(f"To add or refresh the companion skill, run ui-motion skills --client {args.client}")
    print(instruction(args.client))
    print(config if isinstance(config, str) else json.dumps(config, indent=2))
    py, arguments = command()
    if not args.allow_root:
        if args.client == "codex":
            print("CLI alternative:", pretty_cmd(["codex", "mcp", "add", SERVER, "--", py, *arguments]))
        elif args.client == "claude-code":
            print(
                "CLI alternative:",
                pretty_cmd(["claude", "mcp", "add", "--scope", "user", SERVER, "--", py, *arguments]),
            )
    if args.apply:
        if args.client == "codex":
            parser.error("Codex uses TOML; use its built-in UI/CLI or merge the printed TOML manually.")
        merge_json(Path(args.apply).expanduser(), config, args.yes)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as ex:
        print(f"Configuration stopped: {ex}", file=sys.stderr)
        sys.exit(1)
