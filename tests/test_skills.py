"""Companion skill discovery, publishing and ownership in fake home directories."""

import contextlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import configure
import installer


class SkillTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.home = root / "User Name"
        self.home.mkdir()
        self.config = self.home / "config/ui-motion-mcp/runtime.json"
        self.source = root / "download"
        self.skill = self.source / installer.SKILL_FILE
        self.skill.parent.mkdir(parents=True)
        self.skill.write_bytes(b"the original skill")
        self.codex = self.home / ".agents/skills/ui-motion/SKILL.md"
        silence = contextlib.redirect_stdout(io.StringIO())
        silence.__enter__()
        self.addCleanup(silence.__exit__, None, None, None)

    def plan(self, clients=(), owned=None, remove=False):
        return installer.skill_plan(
            self.home,
            self.config,
            {"skills": owned or {}},
            clients,
            None if remove else self.source,
            remove=remove,
        )

    def test_all_clients_and_zip(self):
        self.assertEqual(set(configure.CLIENTS), set(installer.SKILL_CLIENTS))
        owned, changes = self.plan(configure.CLIENTS)
        self.assertFalse(self.codex.exists())
        installer.commit_files(changes)
        folders = (".agents", ".claude", ".copilot", ".codeium/windsurf", ".cline", ".roo")
        self.assertEqual(len(owned), len(folders) + 2)
        for folder in folders:
            self.assertEqual(
                (self.home / folder / "skills/ui-motion/SKILL.md").read_bytes(), self.skill.read_bytes()
            )
        exports = self.config.parent / "exports"
        with zipfile.ZipFile(exports / "ui-motion.zip") as archive:
            self.assertEqual(archive.namelist(), ["ui-motion/SKILL.md"])
            self.assertEqual(archive.read("ui-motion/SKILL.md"), self.skill.read_bytes())
        self.assertEqual((exports / "ui-motion/SKILL.md").read_bytes(), self.skill.read_bytes())
        self.assertEqual(self.plan(configure.CLIENTS, owned), (owned, []))

    def test_detect_only_existing_profiles(self):
        self.assertEqual(installer.detected_clients(self.home), set())
        for folder in (".codex", ".gemini", ".cursor", "AppData/Roaming/Claude"):
            (self.home / folder).mkdir(parents=True)
        clients = installer.detected_clients(self.home)
        self.assertEqual(clients, {"codex", "gemini", "cursor", "claude-desktop"})
        self.assertEqual(len(self.plan(clients)[1]), 2)

    def test_update_and_preserve_customization(self):
        owned, changes = self.plan(["codex"])
        installer.commit_files(changes)
        self.skill.write_bytes(b"new version")
        owned, changes = self.plan([], owned)
        installer.commit_files(changes)
        self.assertEqual(self.codex.read_bytes(), b"new version")
        self.codex.write_bytes(b"my local edits")
        self.assertEqual(self.plan(["codex"], owned)[1], [])
        self.assertEqual(self.plan([], owned, remove=True)[1], [])
        self.assertEqual(self.plan(["codex"])[0], {})
        self.assertEqual(self.codex.read_bytes(), b"my local edits")

    def test_conflict_rolls_back_previous_write(self):
        _, changes = self.plan(["codex", "cline"])
        first, second = [item[0] for item in changes]
        second.parent.mkdir(parents=True)
        second.write_text("concurrent change")
        with self.assertRaisesRegex(ValueError, "changed since preview"):
            installer.commit_files(changes)
        self.assertFalse(first.exists())
        self.assertEqual(second.read_text(), "concurrent change")

    def test_reject_redirected_skill_path(self):
        try:
            (self.home / ".agents").symlink_to(self.source, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaisesRegex(ValueError, "linked"):
            self.plan(["codex"])
