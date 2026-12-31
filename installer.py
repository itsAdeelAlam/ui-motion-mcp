"""Per-user installer and standalone launcher. Requires only the Python standard library."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
MANAGED = Path(__file__).name == "launcher.py"
# Keep these routes in the standalone launcher so upgrades and removal also
# work when the original checkout or the managed Python package is unavailable.
SKILL_FILE = "skills/ui-motion/SKILL.md"
SKILL_ROOTS = {
    "codex": ".agents/skills",
    "cursor": ".agents/skills",
    "gemini": ".agents/skills",
    "claude-code": ".claude/skills",
    "vscode": ".copilot/skills",
    "windsurf": ".codeium/windsurf/skills",
    "cline": ".cline/skills",
    "roo": ".roo/skills",
}
SKILL_CLIENTS = (*SKILL_ROOTS, "claude-desktop", "generic")


def detected_clients(home):
    """Only use existing profile directories, never launch clients to probe them."""
    profiles = {
        "codex": ".codex",
        "cursor": ".cursor",
        "gemini": ".gemini",
        "claude-code": ".claude",
        "vscode": ".vscode",
        "windsurf": ".codeium/windsurf",
        "cline": ".cline",
        "roo": ".roo",
    }
    found = {name for name, folder in profiles.items() if (home / folder).is_dir()}
    if (home / ".copilot").is_dir():
        found.add("vscode")
    if any(
        (home / path).is_dir()
        for path in ("Library/Application Support/Claude", "AppData/Roaming/Claude", ".config/Claude")
    ):
        found.add("claude-desktop")
    return found


def skill_target(client, home, config):
    if client == "claude-desktop":
        return config.parent / "exports/ui-motion.zip"
    if client == "generic":
        return config.parent / "exports/ui-motion/SKILL.md"
    return home / SKILL_ROOTS[client] / "ui-motion/SKILL.md"


def skill_data(target, content):
    if target.suffix != ".zip":
        return content
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(zipfile.ZipInfo("ui-motion/SKILL.md"), content)
    return out.getvalue()


def check_skill_path(target, home, config):
    # Never follow redirected client directories to modify files outside
    # the selected profile. A symlink in the user's home itself is fine.
    root = config.parent if target.is_relative_to(config.parent / "exports") else home
    current = root
    for part in target.relative_to(root).parts:
        current = current / part
        guard(current)


def skill_plan(home, config, state, clients, src=None, *, remove=False):
    """Preview changes and retain ownership only of files we actually created."""
    old = (state or {}).get("skills", {})
    owned = dict(old)
    targets = {skill_target(c, home, config) for c in clients}
    known = {skill_target(c, home, config) for c in SKILL_CLIENTS}
    targets.update(p for p in known if str(p) in old)
    content = None if remove else (src / SKILL_FILE).read_bytes()
    changes = []
    for path in sorted(targets):
        key = str(path)
        check_skill_path(path, home, config)
        if src and (path.resolve().is_relative_to(src) or path.is_relative_to(src)):
            raise ValueError(f"Skill path would depend on the download: {path}")
        original = path.read_bytes() if path.exists() else None
        if original is not None and old.get(key) != hashlib.sha256(original).hexdigest():
            print("Preserving existing or edited skill:", path)
            continue
        if remove:
            if original is not None:
                print("Remove managed skill:", path)
                changes.append((path, original, None))
            owned.pop(key, None)
            continue
        data = skill_data(path, content)
        owned[key] = hashlib.sha256(data).hexdigest()
        if original != data:
            changes.append((path, original, data))
        print("Skill ready:" if original == data else "Install skill:", path)
        if path.suffix == ".zip":
            print("Claude Desktop requires uploading this ZIP in Skills and enabling it.")
        elif path == skill_target("generic", home, config):
            print("Import this file manually if your host supports Agent Skills.")
    return owned, changes


def commit_files(changes, link=None):
    """Publish the installation record last. Restore earlier files on failure."""
    saved = []
    try:
        for path, expected, data in changes:
            guard(path)
            old = path.read_bytes() if path.exists() else None
            if old != expected:
                raise ValueError(f"File changed since preview: {path}. Retry.")
            if old == data:
                continue
            if data is None:
                path.unlink()
            else:
                atomic(path, data, path == link)
            saved.append((path, old))
    except BaseException:
        for path, old in reversed(saved):
            if old is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, old, path == link)
        raise


def snapshot(path):
    return path.read_bytes() if path.exists() else None


FILES = (
    SKILL_FILE,
    "__init__.py",
    "installer.py",
    "cli.py",
    "server.py",
    "tracking.py",
    "configure.py",
    "smoke_test.py",
    "diagnostics.py",
    "requirements.txt",
    "pyproject.toml",
    "VERSION",
    "README.md",
    "LICENSE",
)
OWNER = "ui-motion-mcp/1"


def locations(platform, home, env):
    def directory(name, fallback):
        path = Path(env.get(name, ""))
        return path if path.is_absolute() else fallback

    if platform == "win32":
        local = directory("LOCALAPPDATA", home / "AppData/Local")
        app = local / "Programs/UI Motion MCP"
        return app, local / "UI Motion MCP/runtime.json", app / "ui-motion.cmd"
    if platform == "darwin":
        app = home / "Library/Application Support/UI Motion MCP"
        config = app / "config"
    else:
        app = directory("XDG_DATA_HOME", home / ".local/share") / "ui-motion-mcp"
        config = directory("XDG_CONFIG_HOME", home / ".config") / "ui-motion-mcp"
    return app, config / "runtime.json", home / ".local/bin/ui-motion"


def base_python():
    """Keep the permanent launcher independent of any active virtual environment."""
    base = Path(sys._base_executable or sys.executable).absolute()
    if sys.prefix != sys.base_prefix and base.is_relative_to(sys.prefix):
        # Some Python 3.10 builds report the venv executable here.
        name = "python.exe" if WINDOWS else f"bin/python{sys.version_info.major}.{sys.version_info.minor}"
        candidate = Path(sys.base_prefix) / name
        if candidate.is_file():
            return candidate
        base = base.resolve()
        if base.is_relative_to(sys.prefix):
            raise ValueError("Cannot find the base Python. Deactivate the virtual environment and retry.")
    return base


def python_in(venv):
    return venv / ("Scripts/python.exe" if WINDOWS else "bin/python")


def display(cmd):
    return (subprocess.list2cmdline if WINDOWS else shlex.join)(list(map(str, cmd)))


def approve(args):
    if args.dry_run:
        print("DRY RUN: no changes or environment checks performed.")
        return False
    if args.yes:
        return True
    if not sys.stdin.isatty():
        print("Interactive approval required, or use --yes explicitly.")
        return False
    try:
        return input("Proceed? [y/N] ").strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False


def guard(path):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise ValueError(f"Refusing linked path: {path}")
    if WINDOWS and path.exists() and path.lstat().st_file_attributes & 0x400:
        raise ValueError(f"Refusing reparse point: {path}")


def atomic(path, data, executable=False):
    guard(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if executable:
            os.chmod(tmp, 0o755)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def encode(data):
    return (json.dumps(data, indent=2) + "\n").encode()


def read_state(app):
    guard(app)
    state = app / "installation.json"
    guard(state)
    if not state.exists():
        if app.exists() and any(p.name != "config" or not p.is_dir() for p in app.iterdir()):
            raise ValueError(f"Unrecognized installation directory: {app}")
        return None
    data = json.loads(state.read_bytes())
    if not isinstance(data, dict) or data.get("owner") != OWNER:
        raise ValueError("Unrecognized installation record.")
    if data["active"] == data["previous"]:
        raise ValueError("Duplicate release in installation record.")
    for key in ("active", "previous"):
        if key == "previous" and data[key] is None:
            continue
        if not re.fullmatch(r"release-[a-f0-9]{32}", data[key]):
            raise ValueError("Invalid release name.")
        release = app / data[key]
        guard(release)
        marker = release / ".owner"
        guard(marker)
        if marker.read_text() != OWNER:
            raise ValueError(f"Unrecognized release: {release}")
        guard(release / ".venv")
        guard(python_in(release / ".venv").parent)
        guard(release / "src")
    return data


def wrapper(base, launcher):
    if WINDOWS:
        # Drop the batch context before running Python. Even "exit /b" can
        # reopen this file after uninstall deletes it. The last command
        # supplies the exit code to the caller, including on argument errors.
        return (
            '@echo off\r\n@setlocal DisableDelayedExpansion\r\n@(goto) 2>nul & "'
            + str(base).replace("%", "%%")
            + '" -I "%~dp0launcher.py" %*\r\n'
        ).encode("utf-8")
    return ("#!/bin/sh\nexec " + display([base, "-I", launcher]) + ' "$@"\n').encode()


def source_id(src):
    digest = hashlib.sha256()
    for name in FILES:
        if name == "tracking.py" and (src / "VERSION").read_text().strip() in {"0.2.0", "0.3.0"}:
            continue
        # Older retained sources have no companion skill. Keep their original fingerprint.
        if (
            name == SKILL_FILE
            and not (src / name).exists()
            and (src / "VERSION").read_text().strip() == "0.2.0"
        ):
            continue
        guard(src / name)
        digest.update(name.encode() + b"\0" + (src / name).read_bytes())
    return digest.hexdigest()


def run(cmd, **kwargs):
    print("  " + display(cmd), flush=True)
    subprocess.run(list(map(str, cmd)), check=True, **kwargs)


def verify(py, src, env, test, dev=False):
    prefix = [py, "-E", "-s"] if dev else [py, "-I"]
    run([*prefix, "-m", "pip", "check"])
    for module in ["diagnostics", "smoke_test"] if test else ["diagnostics"]:
        target = [src / (module + ".py")] if dev else ["-m", "ui_motion_mcp." + module]
        run([*prefix, *target], env=env)


def environment(app, config):
    return {
        **os.environ,
        "UI_MOTION_RUNTIME": str(config),
        "UI_MOTION_LAUNCHER": str(app / "launcher.py"),
        "UI_MOTION_BASE_PYTHON": sys.executable,
    }


def launch(app, state, argv):
    if not state:
        raise ValueError("No installation found.")
    py = python_in(app / state["active"] / ".venv")
    env = environment(app, Path(state["config"]))
    cmd = [str(py), "-I", "-m", "ui_motion_mcp.cli", *argv]
    if WINDOWS:
        return subprocess.call(cmd, env=env)
    os.execve(py, cmd, env)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if sys.version_info < (3, 10):
        raise ValueError("Python 3.10 or newer is required.")
    app, config, link = locations(sys.platform, Path.home(), os.environ)
    if MANAGED:
        app = ROOT
    actions = ("skills", "install", "update", "rollback", "uninstall")
    action = "install"
    if MANAGED:
        if not argv or argv[0] not in actions:
            return launch(app, read_state(app), argv)
        action = argv.pop(0)

    parser = argparse.ArgumentParser(description=__doc__)
    if MANAGED and action in ("install", "update"):
        parser.add_argument("source", nargs="?", type=Path, help="Extracted release directory")
    if not MANAGED:
        parser.add_argument("--dev", action="store_true", help="Keep the environment in this checkout")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--yes", action="store_true")
    if action in ("skills", "install", "update"):
        selection = parser.add_mutually_exclusive_group()
        selection.add_argument(
            "--client",
            choices=(*SKILL_CLIENTS, "all"),
            action="append",
            help="Install a companion skill for this client (repeatable). Default: detected profiles.",
        )
        if action != "skills":
            selection.add_argument(
                "--no-skills", action="store_true", help="Skip companion skill changes"
            )
    if action not in ("uninstall", "skills"):
        parser.add_argument("--test", action="store_true")
    args = parser.parse_args(argv)
    dev = getattr(args, "dev", False)
    if dev and args.client:
        parser.error("Use a managed installation for client skills.")
    state = None if dev else read_state(app)
    home = Path.home()
    launcher = app / "launcher.py"
    record = app / "installation.json"
    base = base_python()
    if dev:
        config = ROOT / ".runtime.json"
        guard(ROOT / ".venv")
        guard(python_in(ROOT / ".venv").parent)
    else:
        if state:
            config, link = Path(state["config"]), Path(state["link"])
            if not config.is_absolute() or not link.is_absolute():
                raise ValueError("Invalid installation paths.")
        guard(launcher)
        guard(link)
        for path, key in ((link, "wrapper_hash"), (launcher, "launcher_hash")):
            if path.exists() and (
                not state or hashlib.sha256(path.read_bytes()).hexdigest() != state[key]
            ):
                raise ValueError(f"Refusing to replace an unrelated or modified file: {path}")
        print("Application:", app, "\nCLI:", link, "\nMCP:", display([base, "-I", launcher, "serve"]))
    print("Runtime settings:", config)
    guard(config.parent)
    guard(config)
    record_before = snapshot(record) if not dev else None
    if action == "uninstall":
        if not state:
            raise ValueError("No installation found.")
        _, removals = skill_plan(home, config, state, [], remove=True)
        print("Close MCP clients first. Remove managed releases, launchers and listed skill files.")
        print("Keep client entries, runtime settings, shared dependencies and user media.")
        if approve(args):
            if snapshot(record) != record_before:
                raise ValueError("Installation changed since preview.")
            commit_files(removals)
            if state["previous"]:
                shutil.rmtree(app / state["previous"])
                state["previous"] = None
                atomic(record, encode(state))
            shutil.rmtree(app / state["active"])
            for path in (link, launcher, record):
                path.unlink(missing_ok=True)
            if not any(app.iterdir()):
                app.rmdir()
        return 0

    if action == "rollback":
        if not state or not state["previous"]:
            raise ValueError("No previous release available.")
        previous = app / state["previous"]
        print("Restore:", previous)
        if (previous / "src" / SKILL_FILE).is_file():
            state["skills"], skill_changes = skill_plan(home, config, state, [], previous / "src")
        else:
            print("Previous release has no skill. Keeping the current companion files.")
            skill_changes = []
        if approve(args):
            verify(python_in(previous / ".venv"), previous / "src", environment(app, config), args.test)
            state["active"], state["previous"] = state["previous"], state["active"]
            state["source"] = source_id(previous / "src")
            commit_files([*skill_changes, (record, record_before, encode(state))])
        return 0

    src = ROOT
    if MANAGED:
        if not state:
            raise ValueError("Missing installation record.")
        src = app / state["active"] / "src"
    if MANAGED and action != "skills":
        src = args.source.expanduser().resolve() if args.source else app / state["active"] / "src"
    if not dev and (not MANAGED or getattr(args, "source", None)):
        for path in (app, link, config, base):
            if path.absolute().is_relative_to(src) or path.resolve().is_relative_to(src):
                raise ValueError(f"Permanent path would depend on the download: {path}")
    if not (src / SKILL_FILE).is_file():
        raise ValueError(
            "The release is missing the companion skill. Use the latest download's bootstrap."
        )
    fingerprint = source_id(src)
    owned = (state or {}).get("skills", {})
    skill_changes = []
    if not dev and not getattr(args, "no_skills", False):
        if args.client:
            selected = set(args.client)
        elif MANAGED and action != "skills":
            selected = set()
        else:
            selected = detected_clients(home)
        if "all" in selected:
            selected = set(SKILL_CLIENTS)
        if selected:
            print("Companion skill clients:", ", ".join(sorted(selected)))
        elif not owned:
            print("No client profiles detected. Run ui-motion skills --client NAME after setup.")
        owned, skill_changes = skill_plan(home, config, state, selected, src)
    if action == "skills":
        if state["source"] != fingerprint:
            raise ValueError("Retained source differs from the installed release. Rerun the bootstrap.")
        if skill_changes and approve(args):
            state["skills"] = owned
            commit_files([*skill_changes, (record, record_before, encode(state))])
            print("Restart the selected clients to discover installed skills.")
        return 0
    before = {} if dev else {path: snapshot(path) for path in (config, launcher, link)}
    settings = {}
    if config.exists():
        settings = json.loads(config.read_bytes())
        if (
            not isinstance(settings, dict)
            or set(settings) - {"ffmpeg", "ffprobe"}
            or not all(isinstance(v, str) for v in settings.values())
        ):
            raise ValueError(f"Unexpected runtime file: {config}")
    for name in ("ffmpeg", "ffprobe"):
        path = shutil.which(name) or shutil.which(settings.get(name) or name)
        if not path:
            raise ValueError(f"Missing {name}. Run the platform bootstrap.")
        settings[name] = str(Path(path).absolute())
        if not dev and (
            Path(path).absolute().is_relative_to(src) or Path(path).resolve().is_relative_to(src)
        ):
            raise ValueError(f"{name} must be installed outside the download.")
    print(f"Prepare {src.name} version {(src / 'VERSION').read_text().strip()} from {src}")
    print("Verify the private environment or install the package and dependencies using pip.")
    print("No global pip installations, PATH edits or client registration changes.")
    if dev:
        print("Development environment:", ROOT / ".venv", "(keep the checkout)")
        print("MCP:", display([python_in(ROOT / ".venv"), ROOT / "server.py"]))
    if not approve(args):
        return 0

    env = os.environ.copy() if dev else environment(app, config)
    env.update({"UI_MOTION_FFMPEG": settings["ffmpeg"], "UI_MOTION_FFPROBE": settings["ffprobe"]})
    pip = ["-m", "pip", "--disable-pip-version-check", "install", "--no-input"]
    if dev:
        venv = ROOT / ".venv"
        py = python_in(venv)
        if not venv.exists():
            run([base, "-I", "-m", "venv", venv])
        elif not (venv / "pyvenv.cfg").is_file() or not py.is_file():
            raise ValueError(f"Invalid virtual environment: {venv}")
        run([py, "-I", *pip, "-r", src / "requirements.txt"])
        verify(py, src, env, args.test, dev=True)
        atomic(config, encode(settings))
        print("Development mode:", display([py, src / "configure.py", "--help"]))
        return 0

    reuse = bool(state and state["source"] == fingerprint and action != "update")
    if reuse:
        release = app / state["active"]
        try:
            if source_id(release / "src") != fingerprint:
                raise ValueError("Installed source changed")
            verify(python_in(release / ".venv"), release / "src", env, False)
        except (OSError, ValueError, subprocess.CalledProcessError):
            print("Environment validation failed. Building a replacement.")
            reuse = False

    if not reuse:
        release = app / ("release-" + uuid.uuid4().hex)
        release.mkdir(mode=0o700, parents=True)
    try:
        py = python_in(release / ".venv")
        if not reuse:
            (release / ".owner").write_text(OWNER)
            staged = release / "src"
            staged.mkdir()
            for name in FILES:
                (staged / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src / name, staged / name)
            if source_id(staged) != fingerprint:
                raise ValueError("Source changed during installation.")
            run([base, "-I", "-m", "venv", release / ".venv"])
            run([py, "-I", *pip, staged])
            verify(py, release / "src", env, args.test)
        elif args.test:
            run([py, "-I", "-m", "ui_motion_mcp.smoke_test"], env=env)
        script = (release / "src/installer.py").read_bytes()
        shim = wrapper(base, launcher)
        new = {
            "owner": OWNER,
            "skills": owned,
            "config": str(config),
            "link": str(link),
            "active": release.name,
            "source": fingerprint,
            "wrapper_hash": hashlib.sha256(shim).hexdigest(),
            "launcher_hash": hashlib.sha256(script).hexdigest(),
            "previous": state["previous" if reuse else "active"] if state else None,
        }
        if (read_state(app) if record.exists() else None) != state:
            raise ValueError("Installation changed concurrently. Retry.")
        changes = [
            (config, before[config], encode(settings)),
            (launcher, before[launcher], script),
            (link, before[link], shim),
            *skill_changes,
            (record, record_before, encode(new)),
        ]
        commit_files(changes, link)
    except BaseException:
        if not reuse:
            shutil.rmtree(release, ignore_errors=True)
        raise

    if not reuse and state and state["previous"]:
        try:
            shutil.rmtree(app / state["previous"])
        except OSError as exc:
            print("Old release still in use:", exc, file=sys.stderr)
    print("Ready. Configure a client with", display([link, "configure", "--help"]))
    if skill_changes:
        print("Restart the selected clients to discover installed skills.")
    print("This installation is independent of the downloaded folder.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, KeyError, subprocess.CalledProcessError, OSError) as ex:
        print(f"UI Motion: {ex}", file=sys.stderr)
        sys.exit(1)
