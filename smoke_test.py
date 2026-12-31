"""Local end-to-end test; creates only temporary synthetic files."""

import asyncio
import os

if __package__:
    from .diagnostics import binary
else:
    from diagnostics import binary
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image, ImageDraw


def make_video(path):
    p = subprocess.Popen(
        [
            binary("ffmpeg"),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            "400x240",
            "-framerate",
            "30",
            "-i",
            "pipe:0",
            "-c:v",
            "ffv1",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )
    for i in range(60):
        im = Image.new("RGB", (400, 240), "#e5e7eb")
        d = ImageDraw.Draw(im)
        t = min(1, max(0, (i - 10) / 25))
        x = int(40 + 200 * (1 - (1 - t) ** 3))
        d.rounded_rectangle((x, 70, x + 90, 125), radius=8, fill="#2563eb")
        d.text((x + 10, 90), "Button", fill="white")
        d.ellipse((300, 165, 339, 204), fill="#009966")
        # Background landmarks for camera registration, outside the motion ROI.
        for j in range(12):
            left = 20 + j * 30
            top = 165 + (j % 3) * 13
            d.rectangle((left // 2, top, left // 2 + 7, top + 8), fill="#373737")
        p.stdin.write(im.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("Could not encode a synthetic clip with FFmpeg.")


async def check(path, temp):
    server_path = str(Path(__file__).resolve().with_name("server.py"))
    args = ["-I", "-m", "ui_motion_mcp.server"] if __package__ else [server_path]
    env = {k: v for k, v in os.environ.items() if k.startswith("UI_MOTION_")}
    env["UI_MOTION_ALLOWED_ROOTS"] = str(temp)
    params = StdioServerParameters(command=sys.executable, args=args, env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            assert initialized.instructions
            tools = await session.list_tools()
            print("Discovered tools:", ", ".join(t.name for t in tools.tools))
            assert len(tools.tools) == 12
            for tool in tools.tools:
                assert tool.annotations.readOnlyHint == (tool.name != "export_frame")

            async def call(name, args, image=False):
                r = await session.call_tool(name, args)
                if r.isError:
                    raise RuntimeError(str(r.content))
                if image:
                    assert any(c.type == "image" for c in r.content)
                print("PASS", name)
                return r

            status = await call("health_check", {})
            health = status.structuredContent or json.loads(status.content[0].text)
            assert health["ready"], health["issues"]
            assert health["tools"] == {tool.name: True for tool in tools.tools}, health["tools"]
            await call("probe_video", {"video_path": str(path)})
            await call("frame_at", {"video_path": str(path), "timestamp_s": 0.5}, image=True)
            await call(
                "contact_sheet",
                {"video_path": str(path), "start_s": 0, "end_s": 2, "count": 6},
                image=True,
            )
            timeline = await call(
                "motion_timeline",
                {
                    "video_path": str(path),
                    "start_s": 0,
                    "end_s": 2,
                    "sample_fps": 30,
                    "roi": [0, 60, 400, 80],
                },
            )
            motion = timeline.structuredContent or json.loads(timeline.content[0].text)
            assert "changes" not in motion
            assert motion["samples"] == 60
            assert 1.1 <= motion["motion_intervals"][-1]["end_s"] <= 1.2
            result = await call(
                "track_component",
                {
                    "video_path": str(path),
                    "start_s": 0.3333,
                    "end_s": 1.2,
                    "component_roi": [40, 70, 91, 56],
                    "sample_fps": 30,
                },
            )
            measured = result.structuredContent or json.loads(result.content[0].text)
            assert abs(measured["net_translation_xy_px"][0] - 200) <= 2
            assert measured["rough_easing_candidates"][0]["curve"] == "cubic_ease_out"
            window = {"video_path": str(path), "start_s": 0, "end_s": 2, "summary_only": True}
            box = [40, 70, 91, 56]
            for name, options in (
                ("track_geometry", {"component_roi": box}),
                ("track_multiple_components", {"component_rois": [box, [300, 165, 40, 40]]}),
                ("analyze_spring", {"component_roi": box, "metric": "cx"}),
                ("compensate_camera_motion", {"background_roi": [0, 150, 200, 85]}),
            ):
                response = await call(name, {**window, **options})
                compact = response.structuredContent or json.loads(response.content[0].text)
                assert compact["reliable"] and compact["samples"] == 60, compact
                assert "tracking" not in compact
            for t, filename in [(0, "ref.png"), (1, "render.png")]:
                await call(
                    "export_frame",
                    {"video_path": str(path), "timestamp_s": t, "output_path": str(temp / filename)},
                )
            await call(
                "compare_images",
                {"reference_path": str(temp / "ref.png"), "rendered_path": str(temp / "render.png")},
                image=True,
            )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        path = temp / "demo.mkv"
        make_video(path)
        asyncio.run(check(path, temp))
    print("Smoke test completed.")


if __name__ == "__main__":
    main()
