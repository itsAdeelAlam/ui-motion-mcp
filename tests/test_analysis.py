"""Regression checks on synthetic local footage."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server
import smoke_test


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.clip = str(cls.root / "button.mkv")
        smoke_test.make_video(cls.clip)

    def test_sheet_single_decode_and_real_times(self):
        server._probe.cache_clear()
        with patch("server.run", wraps=server.run) as run:
            data, _ = server.contact_sheet(self.clip, 0, 2, count=16)
        self.assertEqual([Path(c.args[0][0]).stem for c in run.call_args_list], ["ffprobe", "ffmpeg"])
        times = json.loads(data)["actual_timestamps_s"]
        self.assertEqual(len(times), 16)
        self.assertEqual(times, sorted(times))
        self.assertAlmostEqual(times[-1], 59 / 30, places=2)

    def test_legacy_frame_sync_only_for_missing_option(self):
        path = Path(self.clip)
        info = server.metadata(path)
        sample = (bytes(64 * 38 * 3), b"Parsed_showinfo_0 n: 0 pts: 0 pts_time:0")
        missing = RuntimeError("Unrecognized option 'fps_mode'.")
        with patch("server.run", side_effect=[missing, sample]) as run:
            server.extract(path, [0.0], 64, None, info)
            first, second = run.call_args_list
            self.assertIn("-fps_mode", first.args[0])
            self.assertIn("-vsync", second.args[0])
        with patch("server.run", side_effect=RuntimeError("Invalid data")) as run:
            with self.assertRaisesRegex(RuntimeError, "Invalid data"):
                server.extract(path, [0.0], 64, None, info)
            run.assert_called_once()

    def test_last_visible_frame_and_exports(self):
        data, _ = server.frame_at(self.clip, 1.99, roi=[0, 0, 120, 100])
        self.assertAlmostEqual(json.loads(data)["actual_s"], 59 / 30, places=2)
        self.assertEqual(json.loads(data)["returned_size"], [120, 100])
        with self.assertRaises(ValueError):
            server.frame_at(self.clip, 2)
        ref = str(self.root / "ref.png")
        server.export_frame(self.clip, 0, ref)
        with self.assertRaises(FileExistsError):
            server.export_frame(self.clip, 1, ref)
        metrics = json.loads(server.compare_images(ref, ref)[0])
        self.assertEqual(metrics["mean_absolute_channel_error"], 0)
        self.assertEqual(metrics["percent_pixels_with_any_channel_error_over_12"], 0)

    def test_small_tail_and_roi(self):
        result = server.motion_timeline(self.clip, 0, 2)
        self.assertEqual(result["samples"], 60)
        self.assertAlmostEqual(result["motion_intervals"][0]["start_s"], 10 / 30, places=3)
        self.assertAlmostEqual(result["motion_intervals"][-1]["end_s"], 35 / 30, places=3)
        still = server.motion_timeline(self.clip, 0, 2, roi=[0, 0, 400, 40])
        self.assertEqual(still["motion_intervals"], [])
        with self.assertRaises(ValueError):
            server.motion_timeline(self.clip, 0, 2, roi=[0, 0, 401, 40])

    def test_duplicate_buttons(self):
        twin = str(self.root / "two.mkv")
        subprocess.run(
            [
                server.binary("ffmpeg"),
                "-v",
                "error",
                "-i",
                self.clip,
                "-filter_complex",
                "[0:v]crop=352:240:0:0,split[a][b];[a][b]hstack",
                "-c:v",
                "ffv1",
                twin,
            ],
            check=True,
        )
        result = server.track_component(twin, 0, 1.2, [392, 70, 91, 56], include_samples=True)
        self.assertEqual(result["tracking"][0]["x_px"], 392)
        self.assertAlmostEqual(result["tracking"][-1]["x_px"], 592, delta=2)
        self.assertTrue(result["tracking"][0]["ambiguous"])
        self.assertIsNone(result["rough_easing_candidates"])
        self.assertFalse(result["reliable"])

    def test_timeout(self):
        server._probe.cache_clear()
        with patch("server.subprocess.run", side_effect=subprocess.TimeoutExpired("ffprobe", 60)):
            with self.assertRaisesRegex(RuntimeError, "exceeded"):
                server.probe_video(self.clip)

    def test_compact_timeline_matches_details(self):
        summary = server.motion_timeline(self.clip, 0.25, 1.75)
        detail = server.motion_timeline(self.clip, 0.25, 1.75, include_samples=True)
        changes = detail.pop("changes")
        self.assertEqual(summary, detail)
        self.assertEqual(len(changes), summary["samples"] - 1)
        self.assertTrue(any(c["change_bounds_xywh"] for c in changes))
        self.assertGreaterEqual(summary["peak_change_s"], 0.25)
        self.assertLessEqual(summary["peak_change_s"], 1.75)
        track = server.track_component(self.clip, 0, 1.2, [40, 70, 91, 56])
        self.assertNotIn("tracking", track)
        self.assertTrue(track["reliable"])

    def test_metadata_reuse_invalidation_and_access(self):
        import os
        import shutil

        clip = self.root / "copy.mkv"
        shutil.copyfile(self.clip, clip)
        with patch("server.run", wraps=server.run) as run:
            first = server.probe_video(str(clip))
            first["width"] = 0
            self.assertEqual(server.probe_video(str(clip))["width"], 400)
            self.assertEqual(run.call_count, 1)
            st = clip.stat()
            os.utime(clip, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
            server.probe_video(str(clip))
            self.assertEqual(run.call_count, 2)
            allowed = self.root / "allowed"
            allowed.mkdir()
            with patch.dict(os.environ, {"UI_MOTION_ALLOWED_ROOTS": str(allowed)}):
                with self.assertRaises(PermissionError):
                    server.probe_video(str(clip))

    def test_source_rate_and_window_limit(self):
        self.assertEqual(
            [server.sample_rate(rate) for rate in [0, 0.5, 24, 29.97, 120]], [30, 1, 24, 29.97, 60]
        )
        info = server.probe_video(self.clip)
        self.assertEqual(info["max_window_s"], 20)
        info.update(recommended_sample_fps=60, duration_s=1140)
        with patch("server.metadata", return_value=info):
            with self.assertRaisesRegex(ValueError, "10s"):
                server.motion_timeline(self.clip, 1000, 1011)
            self.assertEqual(server.motion_timeline(self.clip, 0, 0.5)["sample_fps"], 60)

    def test_sparse_previews_seek_only_to_requested_times(self):
        from PIL import Image

        info = server.probe_video(self.clip)
        info["duration_s"] = 1140

        def decode(path, stamps, *args):
            self.assertEqual(len(stamps), 1)
            return [(Image.new("RGB", (160, 90)), stamps[0])]

        with (
            patch("server.metadata", return_value=info),
            patch("server.extract", side_effect=decode) as extract,
        ):
            data, _ = server.contact_sheet(self.clip, 0, 1140, count=4)
            self.assertEqual(extract.call_count, 4)
            self.assertGreater(json.loads(data)["actual_timestamps_s"][-1], 1139)
