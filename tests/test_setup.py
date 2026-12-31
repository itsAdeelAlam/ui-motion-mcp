"""Consent, configuration and bootstrap tests with no network or real system writes."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import configure
import installer


class ConfigTests(unittest.TestCase):
    def test_client_formats(self):
        for name in configure.CLIENTS:
            value = configure.render(name)
            if name == "codex":
                self.assertIn("[mcp_servers.ui-motion]", value)
            else:
                key = "servers" if name == "vscode" else "mcpServers"
                spec = value[key]["ui-motion"]
                self.assertTrue(Path(spec["command"]).is_absolute())
                self.assertTrue(Path(spec["args"][0]).is_absolute())
                if name == "vscode":
                    self.assertEqual(spec["type"], "stdio")

    def test_merge_decline_then_approve(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "client.json"
            original = {"some_setting": 7, "mcpServers": {"existing": {"command": "keep"}}}
            target.write_text(json.dumps(original), encoding="utf-8")
            new = configure.render("generic")
            with patch("configure.approved", return_value=False):
                configure.merge_json(target, new)
            self.assertEqual(json.loads(target.read_text()), original)
            self.assertEqual(len(list(Path(td).glob("*.backup-*"))), 0)
            configure.merge_json(target, new, yes=True)
            merged = json.loads(target.read_text())
            self.assertEqual(merged["some_setting"], 7)
            self.assertEqual(merged["mcpServers"]["existing"], {"command": "keep"})
            self.assertEqual(merged["mcpServers"]["ui-motion"], new["mcpServers"]["ui-motion"])
            backups = list(Path(td).glob("*.backup-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(json.loads(backups[0].read_text()), original)
            configure.merge_json(target, new, yes=True)
            self.assertEqual(len(list(Path(td).glob("*.backup-*"))), 1)

    def test_existing_entry_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "client.json"
            target.write_text('{"mcpServers":{"ui-motion":{"command":"existing"}}}')
            with self.assertRaisesRegex(ValueError, "already exists"):
                configure.merge_json(target, configure.render("generic"), yes=True)
            self.assertIn("existing", target.read_text())

    def test_invalid_json_is_not_modified(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "client.json"
            target.write_text("{ // JSONC comment\n}")
            with self.assertRaisesRegex(ValueError, "strict JSON"):
                configure.merge_json(target, configure.render("vscode"), yes=True)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.app, self.config, self.link = installer.locations(sys.platform, self.home, {})
        home = patch("installer.Path.home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.real_locations = installer.locations
        paths = patch("installer.locations", return_value=(self.app, self.config, self.link))
        paths.start()
        self.addCleanup(paths.stop)

    def test_base_python_when_venv_reports_itself(self):
        venv = self.home / "download" / ".venv"
        name = "python.exe" if os.name == "nt" else f"bin/python{sys.version_info.major}.{sys.version_info.minor}"
        expected = self.home / "system" / name
        expected.parent.mkdir(parents=True)
        expected.touch()
        with patch.multiple(
            installer.sys,
            prefix=str(venv),
            base_prefix=str(self.home / "system"),
            _base_executable=str(installer.python_in(venv)),
        ):
            self.assertEqual(installer.base_python(), expected)

    def test_default_safe_and_dry_run(self):
        for args in ([], ["--dry-run"], ["--dry-run", "--yes"], ["--dev", "--dry-run"]):
            with (
                self.subTest(args=args),
                patch("installer.sys.stdin.isatty", return_value=False),
                patch("installer.shutil.which", side_effect=lambda n: str(self.home / n)),
                patch("installer.subprocess.run") as run,
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(installer.main(args), 0)
                run.assert_not_called()
                self.assertEqual(list(self.home.iterdir()), [])

    def test_reject_symlink_before_probing(self):
        with patch.object(installer, "ROOT", self.home), patch("installer.subprocess.run") as run:
            try:
                (self.home / ".venv").symlink_to(self.home, target_is_directory=True)
            except OSError:
                self.skipTest("Symlinks unavailable")
            with self.assertRaisesRegex(ValueError, "linked"):
                installer.main(["--dev", "--dry-run"])
            run.assert_not_called()

    def test_preserve_unrelated_executable(self):
        self.link.parent.mkdir(parents=True)
        self.link.write_text("unrelated")
        with self.assertRaises(ValueError):
            installer.main(["--yes"])
        self.assertEqual(self.link.read_text(), "unrelated")

    def test_install_reuse_and_failed_update(self):
        with (
            patch("installer.shutil.which", side_effect=lambda n: str(self.home / n)),
            patch("installer.run") as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(installer.main(["--yes"]), 0)
            self.assertEqual(run.call_args_list[0].args[0][2:4], ["-m", "venv"])
            self.assertIn("install", run.call_args_list[1].args[0])
            self.assertEqual(run.call_args_list[2].args[0][-2:], ["pip", "check"])
            state = installer.read_state(self.app)
            self.assertTrue(self.link.is_file())
            self.assertTrue(self.config.is_file())
            run.reset_mock()
            installer.main(["--yes"])
            self.assertEqual(run.call_count, 2)
            self.assertEqual(installer.read_state(self.app), state)
            run.side_effect = subprocess.CalledProcessError(1, "pip")
            with self.assertRaises(subprocess.CalledProcessError):
                installer.main(["--yes"])
            self.assertEqual(installer.read_state(self.app), state)
            self.assertEqual(len(list(self.app.glob("release-*"))), 1)

    def test_paths(self):
        app, config, cli = self.real_locations("linux", self.home, {"XDG_DATA_HOME": "relative"})
        self.assertEqual(app, self.home / ".local/share/ui-motion-mcp")
        self.assertEqual(config, self.home / ".config/ui-motion-mcp/runtime.json")
        self.assertEqual(cli, self.home / ".local/bin/ui-motion")
        app, config, _ = self.real_locations(
            "linux",
            self.home,
            {"XDG_DATA_HOME": str(self.home / "data"), "XDG_CONFIG_HOME": str(self.home / "conf")},
        )
        self.assertEqual(app.parent, self.home / "data")
        self.assertEqual(config.parent.parent, self.home / "conf")
        app, config, _ = self.real_locations("darwin", self.home, {})
        self.assertEqual(app, self.home / "Library/Application Support/UI Motion MCP")
        self.assertEqual(config.parent, app / "config")
        app, config, cli = self.real_locations(
            "win32", self.home, {"LOCALAPPDATA": str(self.home / "Local")}
        )
        self.assertEqual(app, self.home / "Local/Programs/UI Motion MCP")
        self.assertEqual(config, self.home / "Local/UI Motion MCP/runtime.json")
        self.assertEqual(cli, app / "ui-motion.cmd")

    def test_dependency_constraints(self):
        import diagnostics

        with patch.object(diagnostics.metadata, "version", return_value="999"):
            versions, issues = diagnostics.requirements()
            self.assertIn("numpy", versions)
            self.assertTrue(any("numpy" in item for item in issues))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Ubuntu/Debian bootstrap mock")
    def test_system_packages_dry_run_and_refusal(self):
        # Tiny synthetic PATH: no ffmpeg, fake apt/sudo. The real package manager is inaccessible.
        source = Path(__file__).resolve().parents[1] / "install.sh"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bindir = root / "bin"
            bindir.mkdir()
            for name in ["dirname", "uname", "bash"]:
                (bindir / name).symlink_to(shutil.which(name))
            (bindir / "python3").symlink_to(sys.executable)
            marker = root / "system-command-ran"
            for name in ("apt-get", "sudo"):
                tool = bindir / name
                tool.write_text("#!/bin/bash\nprintf ran > " + repr(str(marker)) + "\nexit 91\n")
                tool.chmod(0o755)
            shutil.copy(source, root / "install.sh")
            env = {**os.environ, "PATH": str(bindir)}
            for flags in (["--dry-run"], [], ["--dry-run", "--yes"]):
                res = subprocess.run(
                    [shutil.which("bash"), str(root / "install.sh"), *flags],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertIn("apt-get install", res.stdout)
                self.assertFalse(marker.exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Ubuntu/Debian bootstrap mock")
    def test_system_packages_explicit_approval(self):
        source = Path(__file__).resolve().parents[1] / "install.sh"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bindir = root / "bin"
            bindir.mkdir()
            for name in ["dirname", "uname", "bash"]:
                (bindir / name).symlink_to(shutil.which(name))
            (bindir / "python3").symlink_to(sys.executable)
            marker = root / "operations"
            import shlex

            q = shlex.quote
            apt = bindir / "apt-get"
            chmod = q(shutil.which("chmod"))
            apt.write_text(
                '#!/bin/bash\nprintf "%s\\n" "$*" >> ' + q(str(marker)) + "\n"
                'if [[ "$1" == install ]]; then\n'
                + "".join(
                    "printf '#!/bin/bash\\nexit 0\\n' > "
                    + q(str(bindir / name))
                    + "\n"
                    + chmod
                    + " +x "
                    + q(str(bindir / name))
                    + "\n"
                    for name in ("ffmpeg", "ffprobe")
                )
                + "fi\n"
            )
            apt.chmod(0o755)
            sudo = bindir / "sudo"
            sudo.write_text('#!/bin/bash\nexec "$@"\n')
            sudo.chmod(0o755)
            shutil.copy(source, root / "install.sh")
            (root / "installer.py").write_text("import sys; print('PYTHON PHASE', sys.argv[1:])")
            res = subprocess.run(
                [shutil.which("bash"), str(root / "install.sh"), "--yes"],
                env={**os.environ, "PATH": str(bindir)},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertEqual(marker.read_text().splitlines(), ["update", "install -y ffmpeg"])
            self.assertIn("PYTHON PHASE ['--yes']", res.stdout)


class ServerSafetyTests(unittest.TestCase):
    def test_allowlist(self):
        import server

        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            allowed_dir = root / "allowed"
            allowed_dir.mkdir()
            outside = root / "outside.png"
            outside.touch()
            with patch.dict(os.environ, {"UI_MOTION_ALLOWED_ROOTS": str(allowed_dir)}):
                self.assertEqual(server.check_allowed(allowed_dir / "new.png"), allowed_dir / "new.png")
                with self.assertRaises(PermissionError):
                    server.local_file(str(outside), {".png"})


if __name__ == "__main__":
    unittest.main()
