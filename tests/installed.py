"""Exercise the native installer in a disposable profile with real dependencies."""

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"


async def probe(spec, cwd):
    params = StdioServerParameters(**spec, cwd=cwd)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            assert len((await client.list_tools()).tools) == 12
            result = await client.call_tool("health_check", {})
            assert not result.isError
            return result.structuredContent or json.loads(result.content[0].text)


def exercise(folder):
    source = folder / "download"
    home = folder / "test profile"
    home.mkdir()
    (home / ".codex").mkdir()
    shutil.copytree(ROOT / "skills", source / "skills")
    for file in ROOT.iterdir():
        if file.suffix in {".py", ".ps1", ".sh", ".toml", ".md", ".txt"} or file.name in {
            "VERSION",
            "LICENSE",
        }:
            shutil.copyfile(file, source / file.name)
    env = {
        **os.environ,
        "HOME": str(home),
        "USERPROFILE": str(home),
        "LOCALAPPDATA": str(home / "Local"),
        "XDG_CONFIG_HOME": str(home / "config"),
        "XDG_DATA_HOME": str(home / "data"),
    }
    if WINDOWS:
        bootstrap = ["pwsh", "-NoProfile", "-File", source / "install.ps1"]
        flags = ["-Yes", "-Test"]
        dry = "-DryRun"
        cli = home / "Local/Programs/UI Motion MCP/ui-motion.cmd"
    else:
        bootstrap = ["bash", source / "install.sh"]
        flags = ["--yes", "--test"]
        dry = "--dry-run"
        cli = home / ".local/bin/ui-motion"

    def run(*cmd):
        print("Running", *cmd, flush=True)
        return subprocess.run(
            list(map(str, cmd)),
            env=env,
            cwd=folder,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
            timeout=600,
        ).stdout

    try:
        run(*bootstrap, dry)
        skill = home / ".agents/skills/ui-motion/SKILL.md"
        assert not cli.exists() and not skill.exists()
        run(*bootstrap, *flags)
        assert skill.read_bytes() == (source / "skills/ui-motion/SKILL.md").read_bytes()
        health = json.loads(run(cli, "doctor"))
        assert health["ready"] and Path(health["server"]).is_relative_to(home)
        # The wrapper must preserve Python's status even when it exits early
        # to avoid reopening its own deleted batch file during uninstall.
        try:
            run(cli, "install", "--invalid-option")
        except subprocess.CalledProcessError as exc:
            assert exc.returncode == 2, exc.returncode
        else:
            raise AssertionError("Launcher masked an invalid installer option")
        package_skill = Path(health["server"]).parent / "skills/ui-motion/SKILL.md"
        assert package_skill.read_bytes() == skill.read_bytes()
        assert not (source / ".venv").exists()
        generated = folder / "client.json"
        run(cli, "configure", "--client", "generic", "--apply", generated, "--yes")
        spec = json.loads(generated.read_text())["mcpServers"]["ui-motion"]
        assert str(source) not in json.dumps(spec)
        run(*bootstrap, flags[0])
        assert health == json.loads(run(cli, "doctor"))
        shutil.rmtree(source)
        run(cli, "skills", "--client", "all", "--yes")
        assert skill.is_file()
        custom = home / ".cline/skills/ui-motion/SKILL.md"
        custom.write_text("my version")
        assert (Path(health["runtime"]).parent / "exports/ui-motion.zip").is_file()
        assert asyncio.run(probe(spec, folder))["server"] == health["server"]
        run(cli, "self-test")
        run(cli, "update", "--yes")
        assert asyncio.run(probe(spec, folder))["server"] != health["server"]
        run(cli, "rollback", "--yes")
        assert asyncio.run(probe(spec, folder))["server"] == health["server"]
        run(cli, "uninstall", "--dry-run")
        assert cli.exists()
        run(cli, "uninstall", "--yes")
        assert not skill.exists() and custom.read_text() == "my version"
        assert not cli.exists() and not Path(health["server"]).exists()
        assert Path(health["runtime"]).is_file() and generated.is_file()
        print("Installation lifecycle passed.")
    except subprocess.CalledProcessError as exc:
        print(exc.stdout)
        raise


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp).resolve())
