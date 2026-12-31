"""Runtime diagnostics shared by the installer, CLI and MCP server."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text(encoding="utf-8").strip()


def runtime_path():
    return Path(os.environ.get("UI_MOTION_RUNTIME", HERE / ".runtime.json"))


def binary(name):
    override = os.environ.get("UI_MOTION_" + name.upper())
    if override:
        return shutil.which(override)
    path = runtime_path()
    if path.is_file():
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or not isinstance(data.get(name, ""), str):
            raise ValueError(f"Invalid runtime settings: {path}")
        saved = data.get(name)
        if saved and Path(saved).is_absolute() and shutil.which(saved):
            return saved
    return shutil.which(name)


def requirements():
    from packaging.requirements import Requirement

    versions, issues = {}, []
    for line in (HERE / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        req = Requirement(line)
        if req.marker and not req.marker.evaluate():
            continue
        try:
            current = metadata.version(req.name)
        except metadata.PackageNotFoundError:
            current = None
        versions[req.name] = current
        if not current or not req.specifier.contains(current):
            issues.append(f"Expected {req}, found {current or 'missing'}")
    return versions, issues


def report():
    try:
        versions, issues = requirements()
    except ImportError as exc:
        versions, issues = {}, [str(exc)]
    tools = {}
    for name in ("ffmpeg", "ffprobe"):
        try:
            tools[name] = binary(name)
            if not tools[name]:
                raise ValueError("missing")
            subprocess.run(
                [tools[name], "-version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=10,
            )
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            issues.append(f"{name}: {exc}")
            tools[name] = None
    try:
        import cv2

        cv = cv2.__version__
    except (ImportError, OSError) as exc:
        issues.append(str(exc))
        cv = None
    try:
        import numpy
        from mcp.server.fastmcp import FastMCP
        from PIL import Image

        core = bool(numpy and Image and FastMCP)
    except (ImportError, OSError) as exc:
        issues.append(str(exc))
        core = False
    video = core and all(tools.values())
    available = dict.fromkeys(("frame_at", "contact_sheet", "motion_timeline", "export_frame"), video)
    tracking_tools = (
        "track_component",
        "track_geometry",
        "track_multiple_components",
        "analyze_spring",
        "compensate_camera_motion",
    )
    available.update(dict.fromkeys(tracking_tools, video and bool(cv)))
    available.update(
        health_check=core,
        probe_video=core and bool(tools["ffprobe"]),
        compare_images=core,
    )
    return {
        **tools,
        "version": VERSION,
        "server": str(HERE / "server.py"),
        "interpreter": sys.executable,
        "python": sys.version.split()[0],
        "launcher": os.environ.get("UI_MOTION_LAUNCHER"),
        "runtime": str(runtime_path()),
        "allowed_roots": os.environ.get("UI_MOTION_ALLOWED_ROOTS", "").split(os.pathsep)
        if os.environ.get("UI_MOTION_ALLOWED_ROOTS")
        else [],
        "opencv": cv,
        "numpy": versions.get("numpy"),
        "pillow": versions.get("Pillow"),
        "dependencies": versions,
        "tools": available,
        "issues": issues,
        "ready": not issues,
    }


if __name__ == "__main__":
    if __package__ and not (HERE / "skills/ui-motion/SKILL.md").is_file():
        sys.exit("Companion skill missing. Run install.sh or install.ps1 from the new release.")
    status = report()
    if not status["ready"]:
        print(json.dumps(status, indent=2), file=sys.stderr)
        sys.exit(1)
    if __package__:
        from . import server
    else:
        import server
    print("Verified UI Motion", VERSION, "at", server.__file__)
