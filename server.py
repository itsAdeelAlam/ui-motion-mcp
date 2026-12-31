"""Local, CPU-first video inspection tools for MCP-compatible AI agents."""

from __future__ import annotations

import io
import json
import math
import os
import re
import subprocess
import tempfile
import threading
from contextlib import closing
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np
from mcp.server.fastmcp import FastMCP, Image
from mcp.types import ToolAnnotations
from PIL import Image as PILImage
from PIL import ImageDraw

mcp = FastMCP(
    "UI Motion Analyzer",
    instructions=(
        "Probe once. Use original seconds and coded [x,y,width,height] pixels. "
        "Prefer summary_only=true. Default sampling follows source FPS up to 60, max 600 frames. "
        "Use overlapping windows and verify uncertain matches or cuts with frame_at."
    ),
)
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".gif"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


if __package__:
    from . import tracking
    from .diagnostics import binary, report
else:
    import tracking
    from diagnostics import binary, report


def check_allowed(path: Path) -> Path:
    """Optional allowlist; when set, restrict access to selected folders."""
    raw = os.environ.get("UI_MOTION_ALLOWED_ROOTS")
    if raw:
        roots = [Path(p).expanduser().resolve(strict=True) for p in raw.split(os.pathsep) if p]
        if not roots or not any(path == root or root in path.parents for root in roots):
            raise PermissionError("Path is outside UI_MOTION_ALLOWED_ROOTS.")
    return path


def local_file(path: str, extensions: set[str]) -> Path:
    p = check_allowed(Path(path).expanduser().resolve(strict=True))
    if not p.is_file() or p.suffix.lower() not in extensions:
        raise ValueError(f"Expected a local file with extension in {sorted(extensions)}")
    return p


def resolve_command(args):
    if args[0] in {"ffmpeg", "ffprobe"}:
        executable = binary(args[0])
        if not executable:
            raise RuntimeError(
                f"{args[0]} not found. Run the consent-first installer or supply its absolute path."
            )
        args = [executable, *args[1:]]
    return args


def run(args, timeout=60, *, logs=False):
    try:
        result = subprocess.run(resolve_command(args), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{args[0]} exceeded {timeout}s. Try a shorter clip or smaller crop."
        ) from exc
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-1500:])
    return (result.stdout, result.stderr) if logs else result.stdout


def metadata(p: Path) -> dict:
    # Every public call resolves and checks its input before looking up metadata.
    st = p.stat()
    identity = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return _probe(p, identity, binary("ffprobe")).copy()


@lru_cache(maxsize=32)
def _probe(p, identity, executable):
    if not executable:
        raise RuntimeError("FFprobe is unavailable. Run ui-motion doctor.")
    raw = run(
        [
            executable,
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,avg_frame_rate,duration,codec_name:format=duration",
            "-of",
            "json",
            str(p),
        ]
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    if not streams:
        raise ValueError("No video stream found.")
    s = streams[0]

    def number(value, default=0.0):
        try:
            v = float(value)
            return v if math.isfinite(v) else default
        except (TypeError, ValueError):
            return default

    try:
        fps = float(Fraction(s.get("avg_frame_rate", "0/1")))
    except (ValueError, ZeroDivisionError):
        fps = 0
    duration = number(s.get("duration")) or number(data.get("format", {}).get("duration"))
    return {
        "path": str(p),
        "width": s["width"],
        "height": s["height"],
        "average_fps": fps,
        "recommended_sample_fps": sample_rate(fps),
        "max_window_s": math.floor(600000 / sample_rate(fps)) / 1000,
        "duration_s": duration or None,
        "codec": s.get("codec_name"),
        "rotation_note": "Frames use the coded orientation (no autorotate).",
        "timing_note": "Requested timestamps and sampled timeline positions are approximate on variable-frame-rate video.",
    }


def ffmpeg_input(p: Path, seconds: float) -> list[str]:
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Timestamp must be finite and non-negative.")
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-ss",
        str(seconds),
        "-noautorotate",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(p),
        "-map",
        "0:v:0",
        "-an",
        "-sn",
        "-dn",
    ]


def roi_check(roi: list[int] | None, w: int, h: int):
    if roi is None:
        return None
    if len(roi) != 4:
        raise ValueError("ROI must be [x, y, width, height] in original coded video pixels.")
    x, y, rw, rh = roi
    if min(x, y) < 0 or min(rw, rh) <= 0 or x + rw > w or y + rh > h:
        raise ValueError("ROI is outside the image.")
    return x, y, rw, rh


def extract(p, stamps, max_side, roi, info):
    """Decode the first frame at or after each requested time in a single pass."""
    if not 64 <= max_side <= 2560:
        raise ValueError("max_side must be between 64 and 2560.")
    if not all(math.isfinite(t) and t >= 0 for t in stamps):
        raise ValueError("Timestamps must be finite and non-negative.")
    if info["duration_s"] is not None and stamps[-1] >= info["duration_s"]:
        raise ValueError("Timestamp must be before the end of the video.")
    region = roi_check(roi, info["width"], info["height"])
    w, h = region[2:] if region else (info["width"], info["height"])
    factor = min(1.0, max_side / max(w, h))
    sw, sh = max(1, round(w * factor)), max(1, round(h * factor))
    filters = []
    if region:
        x, y, rw, rh = region
        filters.append(f"crop={rw}:{rh}:{x}:{y}:exact=1")
    filters.extend([f"scale={sw}:{sh}:flags=lanczos", "format=rgb24", "showinfo"])
    start = stamps[0]
    # Preserve presentation times after seeking. Select each crossing once,
    # even if multiple requested times fall between two presentation timestamps.
    offsets = [max(0, t - 0.000001) for t in stamps]
    expr = "+".join(f"gte(t,{t:.8f})*(isnan(prev_t)+lt(prev_t,{t:.8f}))" for t in offsets)
    select = [f"trim=end={offsets[-1] + 2:.8f}", f"select='{expr}'"]
    cmd = ffmpeg_input(p, start)
    cmd[1:1] = ["-copyts", "-start_at_zero"]
    cmd[cmd.index("error")] = "info"
    cmd += ["-vf", ",".join(select + filters)]
    output = ["-frames:v", str(len(stamps)), "-f", "rawvideo", "pipe:1"]
    sync = ["-fps_mode", "passthrough"]
    try:
        data, log = run(cmd + sync + output, logs=True)
    except RuntimeError as exc:
        # FFmpeg before 5.1 only supports the legacy global option.
        if "Unrecognized option 'fps_mode'" not in str(exc):
            raise
        sync = ["-vsync", "0"]
        data, log = run(cmd + sync + output, logs=True)
    times = [
        float(t)
        for t in re.findall(
            rb"Parsed_showinfo_\d+[^\n]*?\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([-\d.eE+]+)", log
        )
    ]
    size = sw * sh * 3
    if len(data) % size or len(times) < len(data) // size:
        raise RuntimeError("Could not read decoded frame timestamps from FFmpeg.")
    decoded = [
        (PILImage.frombytes("RGB", (sw, sh), data[i * size : (i + 1) * size]), times[i])
        for i in range(len(data) // size)
    ]
    # Requests in the final frame's display interval can fall after its PTS.
    # Seek back just over a frame, then widen the window for sparse VFR clips.
    if not decoded or decoded[-1][1] < stamps[-1] - 0.0001:
        step = 1.01 / (info["average_fps"] or 30)
        for back in (step, max(1, step * 4), max(10, step * 16)):
            earlier = max(0, stamps[-1] - back)
            cmd = ffmpeg_input(p, earlier)
            cmd[1:1] = ["-copyts", "-start_at_zero"]
            cmd[cmd.index("error")] = "info"
            # Keep only the last decoded frame in memory.
            last = None
            with tempfile.TemporaryFile() as err:
                args = cmd + [
                    "-vf",
                    ",".join([f"trim=end={stamps[-1] + 0.001}", *filters]),
                    *sync,
                    "-f",
                    "rawvideo",
                    "pipe:1",
                ]
                with closing(raw_frames(args, size, err, 60)) as frames:
                    for frame in frames:
                        last = frame
                if last is not None:
                    err.seek(0)
                    times = re.findall(rb"Parsed_showinfo_\d+[^\n]*?\bpts_time:([-\d.eE+]+)", err.read())
                    if not times:
                        raise RuntimeError("Missing final frame timestamp.")
                    decoded.append((PILImage.frombytes("RGB", (sw, sh), last), float(times[-1])))
                    break
            if earlier == 0:
                break
    if not decoded:
        raise ValueError("No frames found for the requested time.")
    return [
        next((pair for pair in decoded if pair[1] >= stamp - 0.0001), decoded[-1]) for stamp in stamps
    ]


def raw_frames(args, size, err, timeout):
    """Read complete frames, draining stderr separately and bounding blocked reads."""
    with subprocess.Popen(resolve_command(args), stdout=subprocess.PIPE, stderr=err) as proc:
        expired = threading.Event()

        def stop():
            expired.set()
            proc.kill()

        timer = threading.Timer(timeout, stop)
        timer.start()
        try:
            while data := proc.stdout.read(size):
                if len(data) != size:
                    if not expired.is_set():
                        raise RuntimeError("Incomplete frame from FFmpeg.")
                    break
                yield data
            proc.wait()
            if expired.is_set():
                raise RuntimeError(f"FFmpeg exceeded {timeout}s. Shorten the interval.")
            if proc.returncode:
                err.seek(max(0, err.tell() - 1500))
                raise RuntimeError(err.read().decode(errors="replace"))
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def decoded_arrays(args, sw, sh, color):
    shape = (sh, sw, 3) if color else (sh, sw)
    with (
        tempfile.TemporaryFile() as err,
        closing(raw_frames(args, math.prod(shape), err, 120)) as frames,
    ):
        for data in frames:
            yield np.frombuffer(data, dtype=np.uint8).reshape(shape)


def mcp_image(im: PILImage.Image) -> Image:
    b = io.BytesIO()
    im.save(b, format="PNG")
    return Image(data=b.getvalue(), format="png")


def sample_rate(fps):
    return min(60.0, max(1.0, fps if fps > 0 else 30.0))


def sampled(
    p: Path, start: float, end: float, fps: float, max_side: int, info, roi=None, *, color=False
):
    if not all(map(math.isfinite, [start, end, fps])) or not (0 <= start < end and 1 <= fps <= 60):
        raise ValueError("Require 0 <= start < end and 1 <= sample_fps <= 60.")
    if info["duration_s"] is not None and end > info["duration_s"] + 0.001:
        raise ValueError("end_s exceeds video duration.")
    if (end - start) * fps > 600 + 1e-8:
        raise ValueError(
            f"Maximum 600 samples. Split into windows of at most {math.floor(600000 / fps) / 1000:g}s at {fps:g} FPS with one frame of overlap."
        )
    region = roi_check(roi, info["width"], info["height"])
    w, h = region[2:] if region else (info["width"], info["height"])
    scale = min(1, max_side / max(w, h))
    sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
    filters = []
    if region:
        x, y, rw, rh = region
        filters.append(f"crop={rw}:{rh}:{x}:{y}:exact=1")
    fmt = "bgr24" if color else "gray"
    filters += [f"fps={fps}", f"scale={sw}:{sh}:flags=area", f"format={fmt}"]
    args = ffmpeg_input(p, start) + [
        "-t",
        str(end - start),
        "-vf",
        ",".join(filters),
        "-frames:v",
        "600",
        "-pix_fmt",
        fmt,
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    return decoded_arrays(args, sw, sh, color), w / sw, h / sh


@mcp.tool(annotations=READ_ONLY)
def health_check() -> dict:
    """Check whether local video tools are ready; no network calls."""
    return report()


@mcp.tool(annotations=READ_ONLY)
def probe_video(video_path: str, summary_only: bool = False) -> dict:
    """Probe the original recording once for duration, coded size, recommended FPS and the maximum analysis window in seconds."""
    info = metadata(local_file(video_path, VIDEO_EXTS))
    if summary_only:
        return {
            k: info[k]
            for k in (
                "width",
                "height",
                "duration_s",
                "average_fps",
                "recommended_sample_fps",
                "max_window_s",
            )
        }
    return info


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def frame_at(
    video_path: str, timestamp_s: float, max_side: int = 1600, roi: list[int] | None = None
) -> list:
    """Inspect a boundary in original seconds. Use actual_s for decoded time. Optional roi=[x,y,width,height] in coded pixels."""
    p = local_file(video_path, VIDEO_EXTS)
    info = metadata(p)
    [(im, actual)] = extract(p, [timestamp_s], max_side, roi, info)
    return [
        json.dumps(
            {
                "requested_s": timestamp_s,
                "actual_s": round(actual, 6),
                "source_size": [info["width"], info["height"]],
                "returned_size": list(im.size),
                "roi": roi,
                "note": info["timing_note"],
            }
        ),
        mcp_image(im),
    ]


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def contact_sheet(
    video_path: str,
    start_s: float,
    end_s: float,
    count: int = 8,
    tile_width: int = 520,
    roi: list[int] | None = None,
) -> list:
    """Confirm a candidate interaction in original seconds with 0.5–1 s of padding. Without native video, narrow from sparse overviews. Up to 16 frames. Short events can fall between tiles."""
    p = local_file(video_path, VIDEO_EXTS)
    if not (
        2 <= count <= 16 and 160 <= tile_width <= 640 and 0 <= start_s < end_s and math.isfinite(end_s)
    ):
        raise ValueError("Require 2-16 frames, tile_width 160-640, and start_s < end_s.")
    info = metadata(p)
    if info["duration_s"] and end_s > info["duration_s"] + 0.001:
        raise ValueError("end_s exceeds video duration.")
    end_sample = min(
        end_s, max(start_s, (info["duration_s"] or end_s) - max(0.001, 1 / max(info["average_fps"], 1)))
    )
    stamps = np.linspace(start_s, end_sample, count).tolist()
    # Seeking is cheaper than decoding many minutes between distant tiles.
    # Keep nearby timestamps batched to avoid repeated process startup.
    if (end_sample - start_s) / (count - 1) > 10:
        decoded = [extract(p, [time], tile_width, roi, info)[0] for time in stamps]
    else:
        decoded = extract(p, stamps, tile_width, roi, info)
    ims, actual = zip(*decoded)
    cols = min(4, count)
    rows = math.ceil(count / cols)
    tw, th = max(im.width for im in ims), max(im.height for im in ims)
    sheet = PILImage.new("RGB", (cols * (tw + 12) + 12, rows * (th + 36) + 12), "#111827")
    draw = ImageDraw.Draw(sheet)
    for i, (t, im) in enumerate(zip(actual, ims)):
        x, y = 12 + (i % cols) * (tw + 12), 12 + (i // cols) * (th + 36)
        draw.text((x, y), f"{t:.3f} s", fill="white")
        sheet.paste(im, (x, y + 23))
    return [
        json.dumps(
            {
                "requested_timestamps_s": stamps,
                "actual_timestamps_s": [round(t, 6) for t in actual],
                "roi": roi,
            }
        ),
        mcp_image(sheet),
    ]


@mcp.tool(annotations=READ_ONLY)
def motion_timeline(
    video_path: str,
    start_s: float,
    end_s: float,
    sample_fps: float | None = None,
    roi: list[int] | None = None,
    threshold: int = 12,
    changed_fraction: float = 0.001,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Measure a short interaction in original seconds. Defaults to source FPS capped at 60, at most 600 samples. Crop to the travel area with roi=[x,y,width,height]. summary_only omits samples and echoed inputs."""
    include_samples = include_samples and not summary_only
    if not 1 <= threshold <= 255 or not 0 < changed_fraction <= 1:
        raise ValueError("threshold must be 1-255; changed_fraction must be in (0,1].")
    p = local_file(video_path, VIDEO_EXTS)
    info = metadata(p)
    if sample_fps is None:
        sample_fps = info["recommended_sample_fps"]
    frames, sx, sy = sampled(p, start_s, end_s, sample_fps, 640, info, roi)
    samples = 1
    peak_fraction = 0.0
    peak_time = None
    changes = []
    active = []
    with closing(frames):
        previous = next(frames, None)
        if previous is None:
            raise ValueError("No frames decoded in that interval.")
        for i, frame in enumerate(frames, 1):
            samples += 1
            diff = np.subtract(frame, previous, dtype=np.int16)
            np.abs(diff, out=diff)
            previous = frame
            mask = diff >= threshold
            fraction = np.count_nonzero(mask) / mask.size
            if fraction >= changed_fraction:
                active.append(i)
            if fraction > peak_fraction:
                peak_fraction = fraction
                peak_time = round(start_s + i / sample_fps, 4)
            if not include_samples:
                continue
            bounds = None
            if fraction:
                # Project onto each axis rather than enumerating all changed pixels.
                xs = np.flatnonzero(mask.any(axis=0))
                ys = np.flatnonzero(mask.any(axis=1))
                x0, y0 = roi[:2] if roi else (0, 0)
                bounds = [
                    round(x0 + int(xs[0]) * sx),
                    round(y0 + int(ys[0]) * sy),
                    round((int(xs[-1]) - int(xs[0]) + 1) * sx),
                    round((int(ys[-1]) - int(ys[0]) + 1) * sy),
                ]
            time = start_s + i / sample_fps
            changes.append(
                {
                    "t_s": round(time, 4),
                    "mean_abs_gray_change": round(float(diff.mean()), 3),
                    "changed_percent": round(100 * fraction, 2),
                    "change_bounds_xywh": bounds,
                }
            )
    spans = []
    for i in active:
        a, b = round(start_s + (i - 1) / sample_fps, 4), round(start_s + i / sample_fps, 4)
        if spans and a - spans[-1]["end_s"] <= 1.5 / sample_fps:
            spans[-1]["end_s"] = b
        else:
            spans.append({"start_s": a, "end_s": b})
    for span in spans:
        span["duration_ms"] = round(1000 * (span["end_s"] - span["start_s"]), 1)
    result = {
        "sample_fps": sample_fps,
        "source_average_fps": info["average_fps"],
        "roi": roi,
        "samples": samples,
        "peak_change_s": peak_time,
        "peak_changed_percent": round(100 * peak_fraction, 3),
        "threshold": threshold,
        "changed_fraction": changed_fraction,
        "motion_intervals": spans,
        **({"changes": changes} if include_samples else {}),
        "note": "Intervals measure threshold crossings. Slow or small animation tails may fall below the threshold. Cursor, cuts, fades and compression can affect it. Sampling cannot recover missing source frames.",
    }
    if summary_only:
        for key in ("note", "source_average_fps", "roi", "threshold", "changed_fraction"):
            del result[key]
    return result


@mcp.tool(annotations=READ_ONLY)
def track_component(
    video_path: str,
    start_s: float,
    end_s: float,
    component_roi: list[int],
    sample_fps: float | None = None,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Track a rigid control during its movement only. Select component_roi=[x,y,w,h] at start_s in coded pixels. Source FPS up to 60, maximum 600 samples. summary_only omits samples and echoed inputs. Discard unreliable fits."""
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError("Install opencv-python-headless in the server environment.") from e
    p = local_file(video_path, VIDEO_EXTS)
    info = metadata(p)
    if sample_fps is None:
        sample_fps = info["recommended_sample_fps"]
    frames, sx, sy = sampled(p, start_s, end_s, sample_fps, 720, info)
    x, y, w, h = roi_check(component_roi, info["width"], info["height"])
    x1, y1 = round(x / sx), round(y / sy)
    x2, y2 = round((x + w) / sx), round((y + h) / sy)
    path = []
    with closing(frames):
        first = next(frames, None)
        if first is None:
            raise ValueError("No frames decoded in that interval.")
        template = first[y1:y2, x1:x2].copy()
        if min(template.shape) < 5 or float(template.std()) < 2:
            raise ValueError("Use a larger, visually distinctive region containing texture or edges.")
        th, tw = template.shape
        radius = max(32, tw, th)
        px, py = x1, y1
        # Frame zero always refers to the user's selection. A global search
        # here also detects similar controls outside the local search window.
        import itertools

        for i, frame in enumerate(itertools.chain([first], frames)):
            left, top = (max(0, px - radius), max(0, py - radius)) if i else (0, 0)
            area = frame[top : py + th + radius, left : px + tw + radius] if i else frame
            scores = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
            _, confidence, _, loc = cv2.minMaxLoc(scores)
            if i == 0:
                loc = (x1, y1)
                confidence = float(scores[y1, x1])
            # Suppress the neighborhood of this peak to find independent matches.
            lx, ly = loc
            scores[max(0, ly - th // 2) : ly + th // 2 + 1, max(0, lx - tw // 2) : lx + tw // 2 + 1] = -2
            competing = float(scores.max()) >= max(0.7, confidence - 0.03)
            if competing and i:
                ys, xs = np.where(scores >= confidence - 0.03)
                nearest = np.argmin((xs + left - px) ** 2 + (ys + top - py) ** 2)
                ax, ay = int(xs[nearest]), int(ys[nearest])
                if math.hypot(ax + left - px, ay + top - py) < math.hypot(lx + left - px, ly + top - py):
                    lx, ly, confidence = ax, ay, float(scores[ay, ax])
            lost = confidence < 0.7
            if not lost:
                px, py = left + lx, top + ly
            path.append(
                {
                    "t_s": round(start_s + i / sample_fps, 4),
                    "x_px": round(x + (px - x1) * sx, 2),
                    "y_px": round(y + (py - y1) * sy, 2),
                    "match_score": round(confidence, 3),
                    "ambiguous": competing,
                    "lost": lost,
                }
            )
    reliable = not any(row["lost"] or row["ambiguous"] for row in path)
    coords = np.array([[row["x_px"], row["y_px"]] for row in path], dtype=float)
    vector = coords[-1] - coords[0]
    distance = float(np.linalg.norm(vector))
    fit = None
    if len(path) >= 5 and distance >= 4 and reliable:
        t = np.linspace(0, 1, len(path))
        progress = (coords - coords[0]) @ vector / distance**2
        curves = {
            "linear": t,
            "cubic_ease_in": t**3,
            "cubic_ease_out": 1 - (1 - t) ** 3,
            "cubic_ease_in_out": np.where(t < 0.5, 4 * t**3, 1 - (-2 * t + 2) ** 3 / 2),
        }
        fit = sorted(
            [
                {"curve": k, "progress_rmse": round(float(np.sqrt(np.mean((v - progress) ** 2))), 4)}
                for k, v in curves.items()
            ],
            key=lambda d: d["progress_rmse"],
        )
    result = {
        "source_average_fps": info["average_fps"],
        "sample_fps": sample_fps,
        "component_roi": component_roi,
        "net_translation_xy_px": vector.tolist(),
        "samples": len(path),
        "ambiguous_samples": sum(row["ambiguous"] for row in path),
        "lost_samples": sum(row["lost"] for row in path),
        "min_match_score": min(row["match_score"] for row in path),
        **({"tracking": path} if include_samples and not summary_only else {}),
        "reliable": reliable,
        "rough_easing_candidates": fit,
        "note": "Lost samples hold the last position. Ambiguous or lost matches suppress easing estimates. Template matching measures translation only; scaling, opacity, morphing, repeated patterns and occlusion can cause false matches. Use a tight movement interval for easing estimates; candidates are not recovered CSS parameters.",
    }
    if summary_only:
        for key in ("note", "source_average_fps", "component_roi"):
            del result[key]
    return result


def measure_shapes(
    video_path,
    start_s,
    end_s,
    boxes,
    sample_fps,
    color_tolerance,
    background_roi,
    include_samples,
    summary_only,
    *,
    metric=None,
    tolerance=0.02,
    target_px=None,
):
    p = local_file(video_path, VIDEO_EXTS)
    info = metadata(p)
    w, h = info["width"], info["height"]
    if w * h > 16_777_216 or max(w, h) > 8192:
        raise ValueError("Shape analysis supports up to 16 megapixels and 8192 pixels per side.")
    for box in boxes:
        if roi_check(box, w, h) is None or min(box[2:]) < 5:
            raise ValueError("Choose a tight component_roi at least 5 pixels wide and high.")
    if not 1 <= color_tolerance <= 128:
        raise ValueError("color_tolerance must be 1–128 per channel.")
    camera = None
    if background_roi is not None or not boxes:
        bg = roi_check(background_roi, w, h) or (0, 0, w, h)
        if min(bg[2:]) < 32 or max(bg[2:]) > 30 * min(bg[2:]):
            raise ValueError(
                "Select a textured background at least 32 pixels per side with aspect ratio <=30."
            )
        camera = tracking.Camera(bg)
    fps = info["recommended_sample_fps"] if sample_fps is None else sample_fps
    frames, _, _ = sampled(p, start_s, end_s, fps, max(w, h), info, color=True)
    tracks = []
    times = []
    with closing(frames):
        for i, frame in enumerate(frames):
            times.append(round(start_s + i / fps, 6))
            if i == 0:
                tracks = [tracking.Shape(frame, box, color_tolerance) for box in boxes]
            inverse = camera.update(frame) if camera else np.eye(2, 3)
            matches = [shape.locate(frame) for shape in tracks]
            # If two tracks converge on one contour, neither identity is safe.
            selected = [data[0] if data else None for _, data in matches]
            for shape, match, box in zip(tracks, matches, selected):
                if box is not None and selected.count(box) > 1:
                    match = ("ambiguous", None)
                shape.record(match, inverse, frame)
    if len(times) < 2:
        raise ValueError("Need at least two frames in the interval.")
    result = {"sample_fps": fps, "samples": len(times)}
    if not summary_only:
        result.update(
            source_average_fps=info["average_fps"],
            component_rois=boxes,
            background_roi=background_roi,
            note="Times use a resampled grid. Geometry follows connected fill. Radius assumes a rounded rectangle. Camera correction requires a static textured background.",
        )
    if camera:
        camera_info = camera.summary(times)
        if not tracks:
            result.update(camera_info)
        else:
            result["camera"] = camera_info
    values = None
    if metric:
        result["metric"] = metric
        issues = [tracking.quality(times, s.history) for s in tracks]
        if not all(q["reliable"] for q in issues):
            result.update(reliable=False, reason="Incomplete tracking.", quality=issues)
        else:
            if metric == "spacing":
                values = [tracking.spacing(a, b) for a, b in zip(tracks[0].history, tracks[1].history)]
            else:
                values = [row[metric] for row in tracks[0].history]
            if None in values:
                result.update(reliable=False, reason="Shape is inconsistent with a rounded rectangle.")
            else:
                result.update(tracking.measure_spring(times, values, tolerance, target_px))
    elif len(tracks) == 1:
        result.update(tracks[0].summary(times))
    elif tracks:
        result.update(tracking.group_summary(times, tracks))
    if include_samples and not summary_only:
        result["tracking"] = [
            {
                "t_s": t,
                **({"metric_px": values[i]} if values is not None else {}),
                **({"components": [shape.history[i] for shape in tracks]} if tracks else {}),
                **({"camera": camera.rows[i]} if camera else {}),
            }
            for i, t in enumerate(times)
        ]
    return result


@mcp.tool(annotations=READ_ONLY)
def track_geometry(
    video_path: str,
    start_s: float,
    end_s: float,
    component_roi: list[int],
    sample_fps: float | None = None,
    color_tolerance: int = 64,
    background_roi: list[int] | None = None,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Measure a filled shape's center, dimensions, rounded corner radius and scale. Tight first-frame box. Optional textured background_roi compensates camera motion."""
    return measure_shapes(
        video_path,
        start_s,
        end_s,
        [component_roi],
        sample_fps,
        color_tolerance,
        background_roi,
        include_samples,
        summary_only,
    )


@mcp.tool(annotations=READ_ONLY)
def track_multiple_components(
    video_path: str,
    start_s: float,
    end_s: float,
    component_rois: list[list[int]],
    sample_fps: float | None = None,
    color_tolerance: int = 64,
    background_roi: list[int] | None = None,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Track 2–12 filled shapes in one pass. Supply tight first-frame boxes in order for adjacent center distances and onset lags. Optional background_roi stabilizes."""
    if not 2 <= len(component_rois) <= 12:
        raise ValueError("Supply 2–12 component_rois.")
    return measure_shapes(
        video_path,
        start_s,
        end_s,
        component_rois,
        sample_fps,
        color_tolerance,
        background_roi,
        include_samples,
        summary_only,
    )


@mcp.tool(annotations=READ_ONLY)
def analyze_spring(
    video_path: str,
    start_s: float,
    end_s: float,
    component_roi: list[int],
    metric: str = "width",
    second_roi: list[int] | None = None,
    target_px: float | None = None,
    tolerance: float = 0.02,
    sample_fps: float | None = None,
    color_tolerance: int = 64,
    background_roi: list[int] | None = None,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Measure one transition including rest. Metric is width, height, cx, cy, radius or spacing (requires second_roi). Peak beyond target is % of travel. Tolerance is a fraction, minimum band 1 px."""
    if metric not in {"width", "height", "cx", "cy", "radius", "spacing"}:
        raise ValueError("Use width, height, cx, cy, radius or spacing.")
    if (metric == "spacing") != (second_roi is not None):
        raise ValueError("Supply second_roi only and always for spacing.")
    if not 0 < tolerance < 0.5 or (target_px is not None and not math.isfinite(target_px)):
        raise ValueError("Require 0 < tolerance < 0.5 and a finite target_px.")
    boxes = [component_roi] if second_roi is None else [component_roi, second_roi]
    return measure_shapes(
        video_path,
        start_s,
        end_s,
        boxes,
        sample_fps,
        color_tolerance,
        background_roi,
        include_samples,
        summary_only,
        metric=metric,
        tolerance=tolerance,
        target_px=target_px,
    )


@mcp.tool(annotations=READ_ONLY)
def compensate_camera_motion(
    video_path: str,
    start_s: float,
    end_s: float,
    background_roi: list[int] | None = None,
    sample_fps: float | None = None,
    include_samples: bool = False,
    summary_only: bool = False,
) -> dict:
    """Estimate pan, zoom, rotation and possible cuts from static background features. Inverse affine maps current to initial pixels. Pass the same background_roi to geometry/spring tools to apply it."""
    return measure_shapes(
        video_path, start_s, end_s, [], sample_fps, 64, background_roi, include_samples, summary_only
    )


@mcp.tool(structured_output=False, annotations=READ_ONLY)
def compare_images(
    reference_path: str, rendered_path: str, max_side: int = 1100, summary_only: bool = False
) -> list:
    """Compare two local screenshots with the same pixel dimensions; summary_only omits the preview."""
    if not 128 <= max_side <= 1600:
        raise ValueError("max_side must be 128-1600.")
    from PIL import ImageChops

    with (
        PILImage.open(local_file(reference_path, IMAGE_EXTS)) as first,
        PILImage.open(local_file(rendered_path, IMAGE_EXTS)) as second,
    ):
        if first.size != second.size:
            raise ValueError(
                f"Images must have identical dimensions first. Got {first.size} and {second.size}."
            )
        pixels = first.width * first.height
        if pixels > 16_777_216 or max(first.size) > 16384:
            raise ValueError(
                "Compare smaller screenshots (up to 16 megapixels and 16384 pixels per side)."
            )
        a, b = first.convert("RGB"), second.convert("RGB")
    # Compute exact metrics in strips to avoid full-size signed channel arrays.
    total = changed = 0
    heat = ImageChops.difference(a, b)
    for y in range(0, heat.height, 128):
        diff = np.asarray(heat.crop((0, y, heat.width, min(heat.height, y + 128))))
        total += int(diff.sum())
        changed += int(np.count_nonzero(diff.max(axis=2) > 12))
    metrics = {
        "dimensions": list(a.size),
        "mean_absolute_channel_error": round(total / (3 * pixels), 3),
        "percent_pixels_with_any_channel_error_over_12": round(100 * changed / pixels, 2),
    }
    if summary_only:
        return [json.dumps(metrics)]
    thumbs = [a, b, heat.point(lambda v: min(v * 4, 255))]
    for im in thumbs:
        im.thumbnail((max_side // 2, max_side // 2))
    w, h = thumbs[0].size
    out = PILImage.new("RGB", (2 * w + 36, 2 * h + 72), "#111827")
    draw = ImageDraw.Draw(out)
    for i, (label, im) in enumerate(zip(["Reference", "Rendered", "Difference (4x amplified)"], thumbs)):
        x, y = 12 + (i % 2) * (w + 12), 12 + (i // 2) * (h + 30)
        draw.text((x, y), label, fill="white")
        out.paste(im, (x, y + 20))
    return [json.dumps(metrics), mcp_image(out)]


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
def export_frame(
    video_path: str,
    timestamp_s: float,
    output_path: str,
    max_side: int = 2560,
    roi: list[int] | None = None,
) -> dict:
    """Save a PNG frame locally to compare with a browser screenshot. Never overwrite an existing file."""
    p = local_file(video_path, VIDEO_EXTS)
    dest = check_allowed(Path(output_path).expanduser().resolve())
    if dest.suffix.lower() != ".png" or not dest.parent.is_dir():
        raise ValueError("Specify a PNG in an existing local directory.")
    [(im, actual)] = extract(p, [timestamp_s], max_side, roi, metadata(p))
    with dest.open("xb") as f:
        im.save(f, format="PNG")
    return {
        "path": str(dest),
        "size": list(im.size),
        "requested_timestamp_s": timestamp_s,
        "actual_s": round(actual, 6),
    }


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
