"""Streaming measurements for filled UI shapes and textured backgrounds."""

from __future__ import annotations

import math

import cv2 as cv
import numpy as np


def rounded(value):
    return round(float(value), 3)


def extrema(times, values):
    low, high = int(np.argmin(values)), int(np.argmax(values))
    return {
        "min": rounded(values[low]),
        "min_s": times[low],
        "max": rounded(values[high]),
        "max_s": times[high],
    }


def measure_spring(times, values, tolerance, target=None):
    """Describe one step response. Percentages use absolute step travel."""
    y = np.asarray(values, dtype=float)
    if len(y) < 6:
        return {"reliable": False, "reason": "Need at least six samples."}
    tail = min(10, max(3, len(y) // 8))
    goal = float(np.median(y[-tail:])) if target is None else target
    step = goal - y[0]
    band = max(1.0, tolerance * abs(step))
    if abs(step) <= 2 * band:
        return {"reliable": False, "reason": "Insufficient net travel for one step."}
    if target is None and np.max(np.abs(y[-tail:] - goal)) > band:
        return {"reliable": False, "reason": "Unstable endpoint. Include a hold or specify target_px."}

    progress = (y - y[0]) / step
    moving = np.flatnonzero(np.abs(y - y[0]) > band)
    if not len(moving):
        return {"reliable": False, "reason": "No motion above tolerance."}
    onset = max(0, int(moving[0]) - 1)
    peak = int(progress.argmax())
    outside = np.flatnonzero(np.abs(y - goal) > band)
    settled = int(outside[-1]) + 1
    # Avoid claiming a settling time based on a single endpoint sample.
    settled_s = times[settled] if settled <= len(y) - 3 else None
    upper, lower = max(y[0], goal), min(y[0], goal)
    return {
        "reliable": True,
        "start_px": rounded(y[0]),
        "target_px": rounded(goal),
        "target_estimated": target is None,
        "onset_s": times[onset],
        "peak_s": times[peak],
        "peak_px": rounded(y[peak]),
        "time_to_peak_ms": rounded(1000 * (times[peak] - times[onset])),
        "peak_beyond_target_pct": rounded(100 * max(0, progress[peak] - 1)),
        "peak_delta_px": rounded(y[peak] - goal),
        "undershoot_pct": rounded(100 * max(0, lower - y.min()) / abs(step)),
        "overshoot_pct": rounded(100 * max(0, y.max() - upper) / abs(step)),
        "settling_band_px": rounded(band),
        "settled_s": settled_s,
        "settling_ms": rounded(1000 * (settled_s - times[onset])) if settled_s is not None else None,
    }


def dominant_color(frame, box):
    """Estimate the fill from the interior, ignoring small glyphs and antialiased edges."""
    x, y, w, h = box
    patch = frame[y + h // 6 : y + h - h // 6, x + w // 6 : x + w - w // 6]
    pixels = patch[:: max(1, h // 64), :: max(1, w // 64)].reshape(-1, 3)
    return np.median(pixels, axis=0)


def corner_radius(contour, w, h):
    # A rounded rectangle loses (4 - pi) * r^2 in its four corners.
    # Use the exterior silhouette so glyph holes do not reduce its area.
    if min(w, h) < 5:
        return None
    area = cv.contourArea(contour)
    if area < 0.96 * cv.contourArea(cv.convexHull(contour)):
        return None
    missing = (w - 1) * (h - 1) - area
    r = math.sqrt(max(0, missing) / (4 - math.pi))
    if r > 0.62 * min(w, h):
        return None
    return min(r, min(w, h) / 2)


class Shape:
    """Local connected-fill tracker. Never substitute a stale box for a lost match."""

    def __init__(self, frame, box, tolerance):
        self.box = box
        self.color = dominant_color(frame, box)
        self.tolerance = tolerance
        self.velocity = np.zeros(2)
        self.history = []

    def locate(self, frame):
        x, y, w, h = self.box
        pad = max(48, w, h)
        left, top = max(0, x - pad), max(0, y - pad)
        crop = frame[top : y + h + pad, left : x + w + pad]
        mask = cv.inRange(crop, self.color - self.tolerance, self.color + self.tolerance)
        contours, _ = cv.findContours(mask, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        previous = np.array([x + w / 2, y + h / 2])
        candidates = []
        for contour in contours:
            u, v, a, b = cv.boundingRect(contour)
            if (
                u == 0
                or v == 0
                or u + a == mask.shape[1]
                or v + b == mask.shape[0]
                or min(a, b) < 4
                or cv.contourArea(contour) < 0.4 * a * b
            ):
                continue
            size_error = max(abs(math.log(a / w)), abs(math.log(b / h)))
            if size_error > math.log(2):
                continue
            center = np.array([left + u + a / 2, top + v + b / 2])
            distance = float(np.linalg.norm(center - previous - self.velocity))
            if distance > max(32, 0.85 * max(w, h)):
                continue
            cost = distance / max(w, h) + 0.6 * size_error
            candidates.append((cost, (left + u, top + v, a, b), contour, center - previous))
        candidates.sort(key=lambda item: item[0])
        if not candidates:
            return "lost", None
        if len(candidates) > 1 and candidates[1][0] - candidates[0][0] < 0.12:
            return "ambiguous", None
        _, box, contour, delta = candidates[0]
        if not self.history and np.linalg.norm(delta) > 0.35 * max(w, h):
            return "lost", None
        return "ok", (box, contour, delta)

    def record(self, match, inverse, frame):
        status, found = match
        if found is None:
            self.history.append({"status": status})
            return
        self.box, contour, self.velocity = found
        x, y, w, h = self.box
        # Follow gradual tint changes only after an unambiguous match.
        fill = dominant_color(frame, self.box)
        if np.max(np.abs(fill - self.color)) <= self.tolerance:
            self.color = fill
        if inverse is None:
            self.history.append({"status": "unregistered"})
            return
        cx, cy = inverse @ [x + w / 2, y + h / 2, 1]
        factor = math.hypot(*inverse[0, :2])
        # Undo the camera angle before measuring the silhouette. Scaling a
        # rotated axis-aligned box alone would inflate non-circular controls.
        if abs(inverse[1, 0]) > 1e-6:
            rotation = inverse[:, :2] / factor
            contour = cv.transform(contour.astype(np.float32), rotation)
            w, h = np.ptp(contour[:, 0], axis=0).astype(float).tolist()
            w, h = w + 1, h + 1
        radius = corner_radius(contour, w, h)
        self.history.append(
            {
                "status": "ok",
                "cx": float(cx),
                "cy": float(cy),
                "width": w * factor,
                "height": h * factor,
                "radius": None if radius is None else radius * factor,
            }
        )

    def summary(self, times):
        valid = [(t, row) for t, row in zip(times, self.history) if row["status"] == "ok"]
        result = quality(times, self.history)
        if not valid:
            return result
        t, data = zip(*valid)
        first, last = data[0], data[-1]

        def state(row):
            return {k: rounded(v) if v is not None else None for k, v in row.items() if k != "status"}

        result.update(first_px=state(first), last_px=state(last), first_s=t[0], last_s=t[-1])
        if not result["reliable"]:
            return result
        result["aspect_ratio_start_end"] = [rounded(r["width"] / r["height"]) for r in (first, last)]
        result["scale_xy"] = [rounded(last[k] / first[k]) for k in ("width", "height")]
        result["translation_xy_px"] = [rounded(last[k] - first[k]) for k in ("cx", "cy")]
        for k in ("width", "height"):
            result[k + "_px"] = extrema(t, [row[k] for row in data])
        result["onset_s"] = next(
            (
                t[i]
                for i, row in enumerate(data)
                if any(abs(row[k] - first[k]) > 1 for k in ("cx", "cy", "width", "height"))
            ),
            None,
        )
        return result


def quality(times, rows):
    """Keep failures visible in compact output, even if tracking resumes."""
    failures = {}
    for t, row in zip(times, rows):
        key = row["status"]
        if key != "ok":
            problem = failures.setdefault(key, {"samples": 0, "first_s": t})
            problem["samples"] += 1
            problem["last_s"] = t
    return {"reliable": not failures, **({"failures": failures} if failures else {})}


def spacing(first, second):
    return math.hypot(first["cx"] - second["cx"], first["cy"] - second["cy"])


def group_summary(times, tracks):
    components = [shape.summary(times) for shape in tracks]
    result = {"components": components, "reliable": all(c["reliable"] for c in components)}
    if not result["reliable"]:
        return result
    distances = []
    for a, b in zip(tracks, tracks[1:]):
        d = [spacing(u, v) for u, v in zip(a.history, b.history)]
        distances.append({"start": rounded(d[0]), "end": rounded(d[-1]), **extrema(times, d)})
    onsets = [c["onset_s"] for c in components]
    start = min((t for t in onsets if t is not None), default=0)
    result["onset_lag_ms"] = [None if t is None else rounded(1000 * (t - start)) for t in onsets]
    result["adjacent_spacing_px"] = distances
    return result


def background_transform(before, after):
    """Estimate previous-to-current similarity using consistent background tracks."""
    before = cv.GaussianBlur(before, (3, 3), 0)
    after = cv.GaussianBlur(after, (3, 3), 0)
    points = cv.goodFeaturesToTrack(before, 300, 0.01, 7, blockSize=5)
    if points is None or len(points) < 6:
        return None
    moved, ok, err = cv.calcOpticalFlowPyrLK(before, after, points, None)
    back, reverse, _ = cv.calcOpticalFlowPyrLK(after, before, moved, None)
    valid = (
        (ok & reverse).ravel().astype(bool)
        & (err.ravel() < 20)
        & (np.linalg.norm(points - back, axis=2).ravel() < 1)
    )
    if valid.sum() < max(6, 0.3 * len(points)):
        return None
    src = points[valid, 0]
    dst = moved[valid, 0]
    mat, inliers = cv.estimateAffinePartial2D(src, dst, method=cv.RANSAC, ransacReprojThreshold=1.5)
    if mat is None or inliers.sum() < max(6, 0.6 * len(src)) or not 0.7 < math.hypot(*mat[0, :2]) < 1.4:
        return None
    if np.linalg.norm(np.ptp(src[inliers.ravel() == 1], axis=0)) < 0.2 * max(before.shape):
        return None
    return mat


class Camera:
    """Map frame coordinates back to frame zero while background evidence is continuous."""

    def __init__(self, roi):
        x, y, w, h = roi
        self.roi = roi
        scale = min(1, 960 / max(w, h))
        self.size = (round(w * scale), round(h * scale))
        self.local = np.array([[scale, 0, -x * scale], [0, scale, -y * scale], [0, 0, 1.0]])
        self.anchor = None
        self.previous = None
        self.total = np.eye(3)
        self.rows = []

    def update(self, frame):
        x, y, w, h = self.roi
        gray = cv.cvtColor(
            cv.resize(frame[y : y + h, x : x + w], self.size, interpolation=cv.INTER_AREA),
            cv.COLOR_BGR2GRAY,
        )
        status = "ok"
        if self.previous is None:
            self.anchor = gray
            self.anchor_transform = self.total
        else:
            # Match directly to one reference to avoid integrating subpixel drift.
            step = background_transform(self.anchor, gray) if self.total is not None else None
            if step is None and self.previous is not self.anchor:
                self.anchor = self.previous
                self.anchor_transform = self.total
                step = background_transform(self.anchor, gray)
            if step is None:
                status = "possible_cut" if cv.absdiff(self.previous, gray).mean() > 24 else "lost"
                self.total = None
            elif self.total is None:
                status = "unregistered"
            else:
                step = np.linalg.inv(self.local) @ np.vstack((step, [0, 0, 1])) @ self.local
                self.total = step @ self.anchor_transform
        self.previous = gray
        row = {"status": status}
        self.rows.append(row)
        if self.total is None:
            return None
        inverse = np.linalg.inv(self.total)[:2]
        row.update(
            scale=round(math.hypot(*self.total[0, :2]), 6),
            translation_xy_px=[rounded(v) for v in self.total[:2, 2]],
            rotation_deg=rounded(math.degrees(math.atan2(self.total[1, 0], self.total[0, 0]))),
            inverse_affine=np.round(inverse, 7).tolist(),
        )
        return inverse

    def summary(self, times):
        result = quality(times, self.rows)
        result["possible_cuts_s"] = [
            t for t, row in zip(times, self.rows) if row["status"] == "possible_cut"
        ]
        if result["reliable"]:
            result.update({k: v for k, v in self.rows[-1].items() if k != "status"})
            result["scale_range"] = [
                min(row["scale"] for row in self.rows),
                max(row["scale"] for row in self.rows),
            ]
        return result
