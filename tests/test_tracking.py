"""Synthetic ground truth for the streaming motion tools."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import numpy as np

import server
import tracking


def encode(path, frames):
    h, w = frames[0].shape[:2]
    subprocess.run(
        [
            server.binary("ffmpeg"),
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pixel_format",
            "bgr24",
            "-video_size",
            f"{w}x{h}",
            "-framerate",
            "20",
            "-i",
            "pipe:0",
            "-c:v",
            "ffv1",
            path,
        ],
        input=b"".join(frame.tobytes() for frame in frames),
        check=True,
    )
    return str(path)


class TrackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        frames = []
        for i, r in enumerate([10, 10, 10, 12, 14, 16, 19, 21, 22, 21, 20, 20, 20, 20, 20, 20]):
            im = np.full((160, 320, 3), 235, np.uint8)
            cv.circle(im, (50, 80), r, (20, 40 + 6 * i, 230), -1)
            cv.rectangle(
                im, (120 + max(0, i - 5) * 3, 65), (159 + max(0, i - 5) * 3, 94), (15, 170, 10), -1
            )
            frames.append(im)
        cls.clip = encode(cls.root / "dots.mkv", frames)
        cls.box = [40, 70, 21, 21]
        cls.other = [120, 65, 40, 30]
        cls.args = (cls.clip, 0, 0.8)
        rng = np.random.default_rng(123)
        base = rng.integers(15, 190, (220, 340), dtype=np.uint8)
        base = cv.cvtColor(base, cv.COLOR_GRAY2BGR)
        cv.circle(base, (130, 160), 15, (0, 0, 245), -1)
        camera = []
        for i in range(16):
            step = np.array([[1 + 0.004 * i, 0, 1.2 * i], [0, 1 + 0.004 * i, 0.3 * i]])
            camera.append(cv.warpAffine(base, step, (340, 220)))
        cls.pan = encode(cls.root / "pan.mkv", camera + [np.full_like(base, 255)] * 4)
        cls.bg = [20, 12, 280, 90]

    def test_geometry_and_tint(self):
        r = server.track_geometry(*self.args, self.box, include_samples=True)
        self.assertTrue(r["reliable"])
        self.assertAlmostEqual(r["last_px"]["radius"], 20, delta=1)
        self.assertEqual(r["width_px"]["max"], 45)
        self.assertEqual(r["width_px"]["max_s"], 0.4)
        self.assertAlmostEqual(r["scale_xy"][0], 41 / 21, places=3)
        self.assertEqual(len(r["tracking"]), 16)
        self.assertEqual(r["translation_xy_px"], [0, 0])

    def test_multi_synchronization_and_spacing(self):
        with patch("server.sampled", wraps=server.sampled) as decode:
            r = server.track_multiple_components(*self.args, [self.box, self.other])
            decode.assert_called_once()
        self.assertTrue(r["reliable"])
        self.assertEqual(r["onset_lag_ms"], [0, 150])
        self.assertEqual(r["adjacent_spacing_px"][0]["end"], 119.501)
        step = server.analyze_spring(*self.args, self.box, "spacing", self.other, target_px=119.5)
        self.assertTrue(step["reliable"])
        self.assertIsNone(step["settled_s"])

    def test_spring_overshoot_and_settling(self):
        r = server.analyze_spring(*self.args, self.box)
        self.assertEqual(r["overshoot_pct"], 20)
        self.assertEqual(r["peak_s"], 0.4)
        self.assertEqual(r["onset_s"], 0.1)
        self.assertEqual(r["settling_ms"], 400)
        self.assertEqual(r["settled_s"], 0.5)
        times = list(range(9))
        reverse = tracking.measure_spring(times, [30, 30, 25, 14, 8, 9, 10, 10, 10], 0.02)
        self.assertEqual(reverse["undershoot_pct"], 10)
        self.assertEqual(reverse["peak_s"], 4)
        self.assertFalse(tracking.measure_spring(times, [0] * 9, 0.02)["reliable"])
        self.assertFalse(
            tracking.measure_spring(times, [0, 1, 2, 4, 7, 9, 11, 14, 16], 0.02)["reliable"]
        )

    def test_camera_and_effective_correction(self):
        r = server.compensate_camera_motion(self.pan, 0, 0.8, self.bg)
        self.assertTrue(r["reliable"])
        self.assertAlmostEqual(r["scale"], 1.06, delta=0.006)
        self.assertAlmostEqual(r["translation_xy_px"][0], 18, delta=1)
        corrected = server.track_geometry(self.pan, 0, 0.8, [115, 145, 31, 31], background_roi=self.bg)
        self.assertTrue(corrected["reliable"])
        self.assertAlmostEqual(corrected["translation_xy_px"][0], 0, delta=1.25)
        self.assertAlmostEqual(corrected["scale_xy"][0], 1, delta=0.06)
        cut = server.compensate_camera_motion(self.pan, 0, 1, self.bg)
        self.assertFalse(cut["reliable"])
        self.assertIn(0.8, cut["possible_cuts_s"])
        self.assertNotIn("inverse_affine", cut)

    def test_loss_and_ambiguity(self):
        r = server.track_multiple_components(*self.args, [self.box, self.box], summary_only=True)
        self.assertFalse(r["reliable"])
        self.assertIn("ambiguous", r["components"][0]["failures"])
        self.assertNotIn("adjacent_spacing_px", r)
        r = server.analyze_spring(*self.args, [0, 0, 8, 8], summary_only=True)
        self.assertFalse(r["reliable"])
        self.assertNotIn("peak_s", r)
        self.assertFalse(server.compensate_camera_motion(*self.args, [0, 0, 80, 40])["reliable"])

    def test_summaries_preserve_measurements(self):
        for fn, args in (
            (server.motion_timeline, self.args),
            (server.track_component, (*self.args, [115, 60, 50, 40])),
            (server.track_geometry, (*self.args, self.box)),
            (server.track_multiple_components, (*self.args, [self.box, self.other])),
            (server.analyze_spring, (*self.args, self.box)),
            (server.compensate_camera_motion, (self.pan, 0, 0.8, self.bg)),
        ):
            with self.subTest(tool=fn.__name__):
                full = fn(*args, include_samples=True)
                short = fn(*args, summary_only=True, include_samples=True)
                self.assertNotIn("tracking", short)
                self.assertNotIn("changes", short)
                self.assertIn("samples", short)
                self.assertEqual(short, {k: full[k] for k in short})
                self.assertLess(len(json.dumps(short)), len(json.dumps(full)))
        probe = server.probe_video(self.clip, summary_only=True)
        self.assertEqual(probe["average_fps"], 20)
        self.assertNotIn("path", probe)
        img = str(self.root / "ref.png")
        server.export_frame(self.clip, 0, img)
        self.assertEqual(
            server.compare_images(img, img, summary_only=True), server.compare_images(img, img)[:1]
        )

    def test_limits(self):
        for boxes in ([], [self.box], [self.box] * 13):
            with self.assertRaises(ValueError):
                server.track_multiple_components(*self.args, boxes)
        for kwargs in (
            {"metric": "size"},
            {"metric": "spacing"},
            {"tolerance": 0},
            {"target_px": float("nan")},
            {"color_tolerance": 0},
            {"background_roi": [0, 0, 4, 4]},
        ):
            with self.assertRaises(ValueError):
                server.analyze_spring(*self.args, self.box, **kwargs)
        with self.assertRaises(ValueError):
            server.track_geometry(*self.args, [310, 0, 20, 20])
        with patch.dict(os.environ, {"UI_MOTION_ALLOWED_ROOTS": str(Path.cwd())}):
            with self.assertRaises(PermissionError):
                server.compensate_camera_motion(*self.args)
