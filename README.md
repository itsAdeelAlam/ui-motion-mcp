# UI Motion MCP

**Give your AI agent eyes for motion.**

A free, CPU-friendly, local video and UI motion analysis toolkit. Inspect screen recordings frame by frame, measure visual changes, track translation, estimate candidate easing curves, and compare rendered screenshots. Use it with MCP-capable AI coding assistants or as a direct command-line tool.

No API key, GPU, or separate video AI model required. The analyzer processes files on your machine; footage, frames and results returned to an AI client may be processed by its model/provider. AI-client subscriptions or usage charges and hardware costs are separate.

For a long demo, [identify the interactions first](#default-workflow-for-long-recordings) and measure only the relevant seconds of the original recording.

## Install for your account

Download or clone the project and open the extracted folder. Review the scripts and requirements before running them. Use your regular account. The normal installer puts the application in a permanent location, with its own Python environment. **You can delete the downloaded folder after installation and client setup.** Keep the system Python and FFmpeg installations.

### Linux and macOS

```bash
bash install.sh --dry-run
bash install.sh --test
"$HOME/.local/bin/ui-motion" doctor
"$HOME/.local/bin/ui-motion" configure --client codex
```

### Windows

Run these commands in PowerShell under your normal script execution policy.

```powershell
.\install.ps1 -DryRun
.\install.ps1 -Test
$ui = "$env:LOCALAPPDATA\Programs\UI Motion MCP\ui-motion.cmd"
& $ui doctor
& $ui configure --client codex
```

### Where files go

| Platform | Application | Runtime settings |
| --- | --- | --- |
| Linux | `~/.local/share/ui-motion-mcp/` | `~/.config/ui-motion-mcp/runtime.json` |
| macOS | `~/Library/Application Support/UI Motion MCP/` | `config/runtime.json` inside that directory |
| Windows | `%LOCALAPPDATA%\Programs\UI Motion MCP\` | `%LOCALAPPDATA%\UI Motion MCP\runtime.json` |

Linux respects absolute `XDG_DATA_HOME` and `XDG_CONFIG_HOME` overrides. Each platform gets its own installation. Install in the same OS that runs your MCP client. Windows and Linux can share recordings if each has access to the files.

The installer prints the absolute CLI and MCP commands. It does not add the CLI to your persistent PATH. In the examples below, use the full CLI path above if `ui-motion` is unavailable in your shell. In PowerShell substitute `& $ui` for `ui-motion`. Client configuration uses the absolute Python executable and permanent launcher, so desktop apps do not need the CLI on PATH.

### Consent and prerequisites

The bootstrap checks for Python 3.10+ with venv and ensurepip, FFmpeg and FFprobe. If anything is missing, it shows the package commands before requesting approval.

| Platform | What to have available | What the installer requests if missing |
| --- | --- | --- |
| Linux | APT, DNF or Pacman, with sudo for a regular account | Distribution Python, virtual environment support and FFmpeg including FFprobe. Minimal APT systems may also need CA certificates for pip. |
| macOS | [Homebrew](https://brew.sh) on PATH or in its default Apple Silicon or Intel location | `python@3.12` and `ffmpeg` |
| Windows | [WinGet](https://learn.microsoft.com/windows/package-manager/winget/) from App Installer | `Python.Python.3.12` and `Gyan.FFmpeg` for the current user |

The scripts do not install package managers. If yours is missing or supplies older tools, install the prerequisites first. System package installation may require administrator privileges. Package managers can update PATH for future shells. The bootstrap locates the installed tools in the current session.

The private install is a separate approval. It uses the configured pip index for build tools and dependencies. An internet connection or a suitable local mirror is required for new packages. Declining leaves completed system changes in place. Dry run previews the plan without running the private environment. For unattended installation, explicitly use `bash install.sh --yes --test` or `.\install.ps1 -Yes -Test`. The approval includes the listed companion skill files. MCP registration is separate.

### Upgrade from an in-place installation

1. Keep the previous folder until the new setup works. Run the normal installer and check `ui-motion doctor`.
2. Run `ui-motion configure --client codex` or select your client below. Replace the old command and arguments in the existing entry. Retain any allowed-directory settings. The JSON merge helper refuses conflicting entries.
3. Fully restart the client. Call `health_check` and confirm the server path is inside the permanent application directory. You can now remove the old downloaded copies. Save personal recordings and exports elsewhere first.

## Maintenance

| Command | Effect |
| --- | --- |
| `ui-motion --version` | Print the active version |
| `ui-motion doctor` | Check installed requirements, dependencies, tool availability, paths and allowed directories |
| `ui-motion self-test` | Exercise all eight tools using temporary synthetic media |
| `ui-motion install` | Verify and repair the managed installation using its retained source |
| `ui-motion update "/path/to/new-release" --test` | Install an extracted release into a new private environment and test it before switching |
| `ui-motion update --test` | Rebuild the current code with compatible dependencies from the configured index |
| `ui-motion rollback` | Switch back to the previous verified environment |
| `ui-motion uninstall` | Remove managed releases, launchers and unchanged managed skills after confirmation |

For a new version you can also run the bootstrap in the new download. Updates do not fetch application code from a remote repository. The application retains one prior release for rollback. Keep your own files outside the managed release directories. Close running clients before maintenance and restart them afterward. Use `--dry-run` to preview a maintenance action. Before uninstalling, remove the MCP registration in each client. Uninstall preserves client files, shared dependencies, runtime settings and user media outside the application directories.

## Companion skill

The managed installer looks for existing client profile folders under your home directory. It previews the selected destinations and copies the [ui-motion skill](skills/ui-motion/SKILL.md) there with the installation approval. Restart the client and check its skill picker. Client support, enabled capabilities and local settings determine whether an agent loads the skill automatically. The MCP server also supplies the workflow in its initialization instructions and tool descriptions.

To select clients explicitly, repeat `--client` on Linux or macOS, or pass a list to `-Client` in PowerShell. To skip skill changes, use `--no-skills` or `-NoSkills`. Development mode leaves user skills alone.

```bash
bash install.sh --client codex --client claude-code --test
ui-motion skills --client cursor --dry-run
ui-motion skills --client cursor
ui-motion skills --client claude-desktop
```

```powershell
.\install.ps1 -Client codex,claude-code -Test
& "$env:LOCALAPPDATA\Programs\UI Motion MCP\ui-motion.cmd" skills --client vscode
```

Use `ui-motion skills` to detect profiles again after installing another client. Use `--client all` only if you want every location, including profiles that do not exist yet. Shared skill directories are visible to other compatible agents. The installer creates a single copy for clients that use the same destination.

| Client | User location or import method |
| --- | --- |
| [Codex](https://developers.openai.com/codex/skills/), [Cursor](https://cursor.com/docs/context/skills), [Gemini CLI](https://geminicli.com/docs/cli/using-agent-skills/) | `~/.agents/skills/ui-motion/SKILL.md` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/ui-motion/SKILL.md` |
| [VS Code with Copilot](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) | `~/.copilot/skills/ui-motion/SKILL.md` |
| [Windsurf Cascade](https://docs.pact.io/ai_tools/installation) | `~/.codeium/windsurf/skills/ui-motion/SKILL.md` |
| [Cline](https://docs.cline.bot/customization/skills) | `~/.cline/skills/ui-motion/SKILL.md` |
| [Roo Code](https://github.com/RooCodeInc/Roo-Code-Docs/blob/main/docs/features/skills.mdx) | `~/.roo/skills/ui-motion/SKILL.md` |
| [Claude Desktop](https://support.claude.com/en/articles/12512180-use-skills-in-claude) | Upload and enable the generated `exports/ui-motion.zip` in Claude’s Skills settings if your account supports custom skills. Repeat after changes. |
| Generic MCP | Import `exports/ui-motion/SKILL.md` if supported, or rely on MCP instructions. |

Here `~` is the home directory of the account running the agent, normally `%USERPROFILE%` on Windows. Both exports live beside `runtime.json` under `exports/`. Nothing is uploaded by the installer. For custom profile roots, remote sessions or portable editions, verify the client's actual skill search paths and use the generic export if necessary.

The installer tracks files it created. It refreshes untouched copies during managed updates, preserves pre-existing or locally edited skills, and removes only unchanged managed copies on uninstall. A conflicting file is reported and left in place. Review any conflicting file before using it. Registration of the MCP server remains a separate step.

**Upgrading from 0.2.0** — run the bootstrap from this download once. The older updater doesn't copy the new skill folder. Scripts consuming the former per-sample responses should pass `include_samples=true` in MCP or `--include-samples` in the CLI.

## Connect your AI client

Use a local client with STDIO support. Generate the configuration separately for each client.

```bash
ui-motion configure --client codex
ui-motion configure --client claude-code
ui-motion configure --client cursor
```

| Client | Configuration option |
| --- | --- |
| OpenAI Codex CLI, desktop or IDE | `--client codex` (TOML / native CLI) |
| Claude Code | `--client claude-code` |
| Claude Desktop | `--client claude-desktop` |
| Cursor | `--client cursor` |
| VS Code / GitHub Copilot | `--client vscode` (servers JSON) |
| Gemini CLI | `--client gemini` |
| Windsurf | `--client windsurf` |
| Cline | `--client cline` |
| Roo Code | `--client roo` |
| Other local STDIO MCP hosts | `--client generic` |

These are configuration templates, **not claims of end-to-end testing against every client version**. Open the desired client's MCP settings and use the printed absolute executable and argument (or merge the provided JSON/TOML into the appropriate config). Restart the client and approve the local server as applicable. The installer does not install client software, sign in or change MCP registrations. The client needs to support image content from MCP to make full use of returned frames, and it must be running on the same machine or an executor with access to the files. A web-only AI without local MCP can use the CLI artifacts below instead.

### Example: Codex desktop

Run `ui-motion configure --client codex`, then Settings → MCP servers → Add server → STDIO. Use name **ui-motion** and the absolute launch paths printed by the helper. Save and restart. Alternatively use the generated Codex CLI command or merge the TOML into an existing settings file without duplicating its table.

### Optional safe JSON merge

For clients that use strict JSON and a top-level `mcpServers` (or VS Code `servers`) object, open their configuration to identify its exact path, then:

```bash
ui-motion configure --client cursor --apply "$HOME/.cursor/mcp.json"
```

The helper previews the addition and asks for separate approval. It preserves unrelated JSON keys, makes a timestamped backup of an existing file, refuses to overwrite an existing different `ui-motion` entry and writes the new file atomically. JSON files containing comments, invalid JSON or TOML are never rewritten; merge their snippet manually. Formatting of strict JSON will be normalized. Do not share backup files, which may contain existing client secrets.

### Limit which files the server can inspect

Add one or multiple directory allowlists when generating your config:

```bash
ui-motion configure --client generic --allow-root "$HOME/Videos/UI"
```

This sets `UI_MOTION_ALLOWED_ROOTS` in the MCP environment. The server checks resolved input and output paths. With no allowlist, it can read supported local files within the permissions of the running user. Keep host tool approval/sandboxing enabled, use a dedicated folder for untrusted inputs, and grant access only to files you have permission to analyze. The allowlist is a defense-in-depth check, not an OS sandbox. Keep FFmpeg and Python dependencies patched.

## Available MCP tools

| Tool | Purpose |
| --- | --- |
| `health_check` | Inspect dependency availability |
| `probe_video` | Duration, coded size, approximate source frame rate |
| `frame_at` | Return an actual image at a selected time, optionally cropped |
| `contact_sheet` | Return up to 16 timestamp-labeled frames |
| `motion_timeline` | Detect pixel-change intervals, energy and changed bounds |
| `track_component` | Track a mostly rigid template with OpenCV and compare candidate easing curves |
| `export_frame` | Write an individual PNG without overwriting |
| `compare_images` | Measure same-size screenshot differences and return a visual panel |

Use the [default workflow](#default-workflow-for-long-recordings) with an absolute path to an authorized video. ROI coordinates are `[x, y, width, height]` in original coded pixels. The server supports MP4, MOV, WebM, MKV, AVI and M4V, as well as GIF input where FFmpeg can decode it. It uses coded orientation, not display rotation. Visual changes are measured, but source CSS/JS, spring parameters, interaction triggers, opacity, and scaling cannot be uniquely reconstructed from video alone. Template matching works best on a distinctive rigid translating element, not arbitrary morphs or fades. Compression, cuts and cursor movement affect measurements; variable-frame-rate timestamp estimates are approximate. Sampling faster than source FPS duplicates frames, not new evidence. Tool calls are bounded in frame count; keep analysis intervals short.

## Direct CLI for any AI assistant

Use `ui-motion` if the assistant has no MCP connection. You can attach the generated images and JSON reports to a chat, or have an AI coding agent call the CLI. Examples (replace example file names with your own):

```bash
ui-motion health
ui-motion probe /absolute/path/reference.mp4
ui-motion sheet /absolute/path/reference.mp4 0 1 --count 8 --output /absolute/path/contact.png
ui-motion motion /absolute/path/reference.mp4 0 1 --fps 30
ui-motion frame /absolute/path/reference.mp4 0.25 --output /absolute/path/keyframe.png
ui-motion track /absolute/path/reference.mp4 0 1 --roi 20 40 100 50
ui-motion compare /absolute/path/reference.png /absolute/path/render.png --output /absolute/path/diff.png
```

Image commands refuse to overwrite existing output. Adjust filenames for your shell/OS. The project intentionally uses local STDIO and a CLI instead of opening a network listener.

The contact sheet labels and frame metadata show decoded presentation times. Frame selection uses the first frame at or after a request and falls back to the last visible frame near the end. Motion analysis uses a resampled grid. By default, changes of 12 gray levels across 0.1% of pixels count as motion. Adjust `--threshold` and `--changed-fraction`, or use `--roi` to focus on a small control. Intervals describe threshold crossings and may miss slow tails. A tracking sample marked `lost` retains its last position. Repeated matches and lost samples suppress easing estimates.

## Default workflow for long recordings

> Review this recording for dropdowns, hover states and panel transitions. List the relevant timestamps, then use UI Motion to measure each interaction. Report duration, displacement, likely easing and any uncertainty.

1. **Find the relevant times.** Start from the user's timestamps. For a broad request, use native video understanding when available to index the relevant events once. The agent performs this review. The local MCP analyzes visual data from a file it can access.
2. **Probe once.** Check duration, coded dimensions, `recommended_sample_fps` and `max_window_s`. Keep the original file and timestamps. No separate clip or re-encoding is needed.
3. **Confirm the window.** Add roughly 0.5–1 second before and after each event, staying within the requested range. For a dropdown near 14:04 in a 19-minute recording, preview 843–846 seconds. Without native review, narrow progressively from sparse previews. Short events can fall between tiles. For exhaustive review, cover the range with overlapping windows, merge duplicate observations and identify any missed sections.
4. **Measure and inspect.** Run `motion_timeline` over the selected seconds. Crop to the component's travel area when appropriate. Inspect uncertain edges with `frame_at`. For translation and easing, trim the tracking window to actual movement and select a distinctive region at its start. Discard unreliable fits.
5. **Validate when implementing.** Compare matching viewport sizes and before, intermediate and after states. Record the implementation to check timing. Distinguish pixel measurements from inferred triggers, spring parameters or CSS.

```bash
ui-motion probe demo.mp4
ui-motion sheet demo.mp4 843 846 --count 6 --output dropdown.png
ui-motion motion demo.mp4 843 846
ui-motion motion demo.mp4 843 846 --roi 300 80 440 400 --include-samples
```

The last command assumes a region in the original recording. Replace it with the actual pixel coordinates. Each call to motion or tracking accepts at most 600 samples. Default sampling follows average source FPS within 1–60, falling back to 30 when unknown. Split longer intervals with at least one frame of overlap. At 60 FPS each window can span 10 seconds. At 30 FPS it can span 20 seconds.

### Performance and privacy

The server uses [FFmpeg input seeking](https://ffmpeg.org/ffmpeg.html#Main-options) and [frame selection and cropping](https://ffmpeg.org/ffmpeg-filters.html). Nearby tiles use a batched decode. When adjacent tiles are over ten seconds apart, the server seeks to each request. Seeking cost depends on the codec and keyframe spacing. A process-local cache keeps up to 32 metadata entries, keyed by file identity, size, timestamps and probe executable. Each call still validates the allowed path. The cache stores no decoded footage and clears on exit.

Following [guidance on efficient tool responses](https://www.anthropic.com/research/writing-tools-for-agents), motion and tracking return summaries by default. Request `include_samples=true` to get `changes` or `tracking` for a detailed curve. The companion follows the [Agent Skills specification](https://agentskills.io/specification) and keeps the core procedure in one small file.

### Optional browser validation

[Playwright MCP](https://github.com/microsoft/playwright-mcp) complements this analyzer. It is **not** required by the video tools, so the installer does not install Node.js, browsers or a second MCP server on your behalf. If you want browser automation, review its official documentation, install Node.js 20+ and register it separately in your AI client's MCP settings (command `npx`, arguments `-y`, `@playwright/mcp@latest`). The first use may download packages or browsers. Use a disposable browser profile for testing.

## Development and tests

Use development mode to work directly in a checkout. **Keep this folder when using development mode.** Its Python environment and `.runtime.json` stay beside the scripts. Development mode does not replace the permanent installation.

```bash
bash install.sh --dev --test
.venv/bin/python configure.py --client codex
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/installed.py
```

Windows uses `.\install.ps1 -Dev -Test` and `.venv\Scripts\python.exe`. The unit tests use temporary files, synthetic footage and simulated package managers. The installation integration test downloads dependencies as needed, deletes a temporary source copy, launches a real MCP session from generated configuration and checks update, rollback and uninstall in a temporary profile. GitHub Actions runs the suite on Ubuntu, macOS and Windows. Check native job results before distributing a release.

The separate [automatic dependency workflow](.github/workflows/bootstrap.yml) exercises real package downloads. It starts with a minimal Ubuntu 24.04 container and disposable macOS and Windows runners with hosted tools excluded from PATH. It checks that a dry run leaves the target packages absent, runs the approved installer, then runs `doctor` and the eight-tool self-test outside the checkout. The macOS job removes the target Homebrew formulae during setup. Use GitHub Actions to rerun it on a disposable runner.

The Python package also provides `ui-motion` and `ui-motion-server` entry points. For direct pip installations, use your Python environment manager for installation, updates and removal. The standalone installer provides the managed lifecycle commands.

## Troubleshooting

Check `ui-motion doctor` and `ui-motion self-test`, then compare the configured launcher with the one reported by the installer. Rerun the bootstrap if Python was moved or removed. Check the client’s MCP logs if a connection fails. Shorten the selected video interval for slow calls.

## Project details

- [FFmpeg](https://ffmpeg.org/download.html)
- [OpenCV](https://github.com/opencv/opencv)
- [Pillow](https://github.com/python-pillow/Pillow)
- [Official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Model Context Protocol](https://modelcontextprotocol.io/)
- [Codex setup](https://learn.chatgpt.com/docs/extend/mcp)
- [Claude Code setup](https://academy.claude.com/courses/build-an-mcp-server/add-a-server-to-claude-code)
- [VS Code setup](https://code.visualstudio.com/docs/agents/reference/mcp-configuration)
- [Gemini CLI setup](https://geminicli.com/docs/tools/mcp-server/)
- [Cline setup](https://docs.cline.bot/mcp/mcp-overview)

MIT-licensed project; upstream dependencies retain their own licenses. Independent project, not affiliated with the named AI providers.
