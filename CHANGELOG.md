# Changelog

## 0.4.0

- Added compact MCP and CLI results with unchanged sampling and measurement precision.
- Added filled-shape geometry, synchronized multi-component tracking, spring measurements and camera compensation.
- Updated the companion skill to reuse evidence and request details only for unresolved questions.
- Use the new download's bootstrap to upgrade from 0.2 or 0.3 so the installer copies the tracking module.

## 0.3.0

- Default to reviewing the recording for relevant timestamps and measuring short windows in the original file.
- Include a portable Agent Skill, managed client installation and Claude ZIP export.
- Seek sparse contact sheets by timestamp, cache file metadata in memory and skip unnecessary per-frame calculations.
- Motion and tracking now default to source FPS capped at 60. Pass `include_samples=true` or `--include-samples` to restore per-sample arrays.
- For upgrades from 0.2.0, run the new bootstrap to copy the skill.

## 0.2.0

- Added per-user installation, separate development mode, stable client launch commands, diagnostics, updates, rollback and uninstall.
- Packaged the CLI and MCP server with isolated Python dependencies and version checks.
- Added batched frame extraction, decoded timestamps, streamed analysis and bounded screenshot comparisons.
- Anchored tracking to the selected region, flagged ambiguous matches and exposed motion sensitivity controls.
- Added native installation, source removal, lifecycle and synthetic analysis tests.

## 0.1.0-preview
- General-purpose local STDIO MCP server with video frame, motion, tracking and comparison tools.
- Consent-first Linux/macOS and Windows bootstrap scripts; safe dry-run mode.
- Private Python environment, absolute FFmpeg/FFprobe paths and client configuration helper.
- Configuration templates for nine named AI coding/development clients plus a generic MCP host.
- Direct offline CLI, optional file-root restrictions, JSON settings backup and conflict protection.
- Synthetic video smoke test, consent/configuration unit tests and native-platform CI workflow.

Preview status: clean installation, OpenCV tracking, macOS and Windows validation remain to be confirmed in CI.
