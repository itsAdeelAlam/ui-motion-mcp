"""Offline CLI for AI clients that do not have MCP, or for manual video inspection."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__:
    from . import configure, diagnostics
else:
    import configure
    import diagnostics


def show(result, output=None):
    if isinstance(result, list):
        if output is None:
            raise ValueError("Image-producing commands require --output.")
        if __package__:
            from .server import check_allowed
        else:
            from server import check_allowed
        p = check_allowed(Path(output).expanduser().resolve())
        if p.suffix.lower() != ".png" or not p.parent.is_dir():
            raise ValueError("Output must be a .png in an existing directory.")
        with p.open("xb") as out:
            out.write(result[1].data)
        print(json.dumps({"image": str(p), "details": json.loads(result[0])}, indent=2))
    else:
        print(json.dumps(result, indent=2))


def dispatch():
    if sys.argv[1:2] == ["configure"]:
        return configure.main(sys.argv[2:])
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=diagnostics.VERSION)
    p.epilog = "Managed installations also support skills, install, update, rollback and uninstall."
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("health", "doctor", "configure", "serve", "self-test"):
        sub.add_parser(name)
    probe = sub.add_parser("probe")
    probe.add_argument("video")
    frame = sub.add_parser("frame")
    frame.add_argument("video")
    frame.add_argument("timestamp", type=float)
    frame.add_argument("--max-side", type=int, default=1600)
    frame.add_argument("--roi", nargs=4, type=int)
    frame.add_argument("--output", required=True)
    for action in ("sheet", "motion", "track"):
        x = sub.add_parser(action)
        x.add_argument("video")
        x.add_argument("start", type=float)
        x.add_argument("end", type=float)
        x.add_argument("--roi", nargs=4, type=int, required=(action == "track"))
        if action == "sheet":
            x.add_argument("--count", type=int, default=8)
            x.add_argument("--output", required=True)
        else:
            x.add_argument("--fps", type=float, help="Override source FPS (1–60)")
            x.add_argument(
                "--include-samples", action="store_true", help="Include per-sample measurements"
            )
        if action == "motion":
            x.add_argument("--threshold", type=int, default=12)
            x.add_argument("--changed-fraction", type=float, default=0.001)
    compare = sub.add_parser("compare")
    compare.add_argument("reference")
    compare.add_argument("rendered")
    compare.add_argument("--output", required=True)
    a = p.parse_args()
    if a.action in ("doctor", "health"):
        status = diagnostics.report()
        print(json.dumps(status, indent=2))
        return int(not status["ready"])
    if __package__:
        from . import server
    else:
        import server
    if a.action == "serve":
        return server.main()
    if a.action == "self-test":
        if __package__:
            from . import smoke_test
        else:
            import smoke_test
        return smoke_test.main()
    elif a.action == "probe":
        show(server.probe_video(a.video))
    elif a.action == "frame":
        show(server.frame_at(a.video, a.timestamp, a.max_side, a.roi), a.output)
    elif a.action == "sheet":
        show(server.contact_sheet(a.video, a.start, a.end, a.count, roi=a.roi), a.output)
    elif a.action == "motion":
        show(
            server.motion_timeline(
                a.video, a.start, a.end, a.fps, a.roi, a.threshold, a.changed_fraction, a.include_samples
            )
        )
    elif a.action == "track":
        show(server.track_component(a.video, a.start, a.end, a.roi, a.fps, a.include_samples))
    elif a.action == "compare":
        show(server.compare_images(a.reference, a.rendered), a.output)


def main():
    try:
        return dispatch()
    except (ValueError, FileNotFoundError, RuntimeError, PermissionError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
