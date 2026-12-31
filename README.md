# UI Motion MCP

**[Download the latest release (ZIP)](https://github.com/itsAdeelAlam/ui-motion-mcp/releases/latest/download/ui-motion-mcp.zip)** · [Release notes](https://github.com/itsAdeelAlam/ui-motion-mcp/releases/latest)

One download works on Windows, macOS, and Linux. [Extract the ZIP and follow the installation steps](#1-install-ui-motion).

Find out how far a button moves, how long a menu takes to open, or why an animation feels bouncy. Give UI Motion a screen recording and ask your AI assistant in plain English. You can also run the measurements yourself in a terminal.

![A purple bookmark button expands to say “Save for later” while a three-dot button slides right. Both return to their starting positions.](docs/buttons.gif)

**Why does the gap stay the same?** The purple button grows from 72 to 248 pixels around its center. Its right edge moves 88 pixels, and the three-dot button moves 88 pixels with it. The gap starts and ends at 16 pixels.

You can try this example with the included four-second GIF. You can follow along without writing code or recording your screen.

| Choose your starting point | Next steps |
| --- | --- |
| I'm new here | [Install](#1-install-ui-motion) → [Connect your assistant](#2-connect-your-ai-assistant) → [Try the example](#3-try-the-example) |
| I've already connected UI Motion | [Copy a prompt for your recording](#use-your-own-recording) |
| I want to work without AI | [Install](#1-install-ui-motion) → [Try the terminal example](#try-it-in-a-terminal) |
| I need help | [Troubleshooting](#troubleshooting) · [Tool reference](#tool-reference) · [Updates](#update-repair-or-uninstall) |

UI Motion is free and runs on your computer. It needs no API key or special graphics card. Your AI app may charge for usage and may send frames or results to its provider. For sensitive recordings, use the terminal commands locally and keep the results on your device.

## 1. Install UI Motion

1. [Download **ui-motion-mcp.zip**](https://github.com/itsAdeelAlam/ui-motion-mcp/releases/latest/download/ui-motion-mcp.zip) on the computer where you'll use UI Motion. If you already downloaded it above, skip to step 2.
2. Open your **Downloads** folder. On Windows, right-click the ZIP and choose **Extract All**. On macOS, double-click it. On Linux, right-click it and choose **Extract Here**.
3. Open the extracted folder and look for `install.sh`, `install.ps1`, and `docs`. If you see a single folder named something like `ui-motion-mcp-v0.4.0`, open that folder too.
4. Follow the steps for [Windows](#windows) or [macOS and Linux](#macos-or-linux). Run each line separately and wait for it to finish.

The first command previews the changes. The second installs UI Motion for your account and tests it with a temporary video. Review each prompt and type `y` to approve. You may see separate prompts for missing software and UI Motion itself. The first installation usually needs internet access.

### Windows

In File Explorer, open the extracted folder. Click the address bar, type `powershell`, and press **Enter**.

```powershell
.\install.ps1 -DryRun
.\install.ps1 -Test
```

Make the `ui-motion` command available in this PowerShell window, then check the installation.

```powershell
$env:Path = "$env:LOCALAPPDATA\Programs\UI Motion MCP;$env:Path"
ui-motion doctor
```

### macOS or Linux

Open Terminal. Type `cd` followed by a space, drag the extracted folder into the window to insert its path, then press **Enter**. On Linux you can also use **Open in Terminal** in the folder's menu if available.

```bash
bash install.sh --dry-run
bash install.sh --test
```

Make the `ui-motion` command available in this terminal window, then check the installation.

```bash
export PATH="$HOME/.local/bin:$PATH"
ui-motion doctor
```

### Check the result

Look for **`Smoke test completed.`** during installation and **`"ready": true`** near the end of the doctor output. If you see `false`, check the `issues` list and [troubleshooting](#troubleshooting).

Keep this terminal open for the next steps. In a new window, repeat just the `$env:Path` or `export PATH` line if the command isn't found. You only install once.

**Using the terminal without an AI assistant?** [Try the example now.](#try-it-in-a-terminal)

## 2. Connect your AI assistant

**MCP** lets your AI app run tools on your computer. The installer can also add a **skill**, a short guide that helps your assistant choose the right measurements. Even with the skill installed, connect the tools once per app. Your app needs to support local MCP servers using **STDIO**.

### Generate the settings

Run the command for your app in the terminal. It prints settings specific to your computer. You'll apply them in the next step.

| AI app | Command |
| --- | --- |
| Codex | `ui-motion configure --client codex` |
| Claude Code | `ui-motion configure --client claude-code` |
| Claude Desktop | `ui-motion configure --client claude-desktop` |
| Cursor | `ui-motion configure --client cursor` |
| VS Code with GitHub Copilot | `ui-motion configure --client vscode` |
| Gemini CLI | `ui-motion configure --client gemini` |
| Windsurf | `ui-motion configure --client windsurf` |
| Cline | `ui-motion configure --client cline` |
| Roo Code | `ui-motion configure --client roo` |
| Other local MCP apps | `ui-motion configure --client generic` |

### Add the connection

Choose the method that matches your app. You only need one.

- **Codex desktop or an app with a setup form.** Open **Settings → MCP servers → Add server** or the equivalent in your app. Select **STDIO**. Fill in the fields below and save.
- **Codex CLI or Claude Code.** If you already use the app's terminal command, copy the part after `CLI alternative:` from the printed output and run it in your terminal.
- **An app with a settings file.** Follow the location printed by the command. Copy only the configuration block. For an empty JSON file, use the whole JSON block. If `mcpServers` or `servers` already exists, add only the `ui-motion` entry inside it. Keep your other servers. [See the optional JSON helper.](#configuration-files-and-folder-access)

| Form field | What to enter |
| --- | --- |
| Name | `ui-motion` |
| Command | The full Python path printed under `command`. Omit the surrounding quotes. |
| Arguments | Enter each item in `args` separately, in order. A normal installation gives you `-I`, the full path to `launcher.py`, and `serve`. Keep a path with spaces together as one item. |

### Check the connection

Fully quit and reopen the AI app. Start a new chat and send this message.

> Use UI Motion's health_check tool. Tell me whether it is ready and list any issues.

If the tool reports `"ready": true`, you're connected. If your assistant cannot find the tool, [check the connection settings](#troubleshooting). You can close the terminal after setup. Your app starts the server when needed.

## 3. Try the example

The file [`docs/buttons.gif`](docs/buttons.gif) is included in the project download. Use the **first two seconds** to measure opening. The buttons return to their original positions later, so comparing the start and end of the entire clip would hide the movement.

### Try it in chat

Open the project folder in your AI app, or replace `docs/buttons.gif` below with the full path to the file on your computer.

> Use UI Motion to analyze the first two seconds of `docs/buttons.gif`. Track both buttons together. What's the purple button's peak width, final width, and settling time? How far does the three-dot button move? Compare the gap before and after. Give me a short answer in pixels and milliseconds and flag any unreliable measurements.

### Try it in a terminal

From the extracted project folder, run these commands. They work in PowerShell, macOS Terminal, and Linux shells after [setup](#1-install-ui-motion).

```sh
ui-motion probe docs/buttons.gif --summary-only
ui-motion multi docs/buttons.gif 0 2 --roi 200 48 72 72 --roi 288 48 72 72 --summary-only
ui-motion spring docs/buttons.gif 0 2 --roi 200 48 72 72 --metric width --summary-only
```

The first command checks the file. The second follows both buttons. The third measures the purple button's bounce. The four numbers after each `--roi` define a box around a button in the first frame. [Learn how to choose your own boxes.](#choose-the-area-to-measure)

### What you should see

| Measurement | Expected result | Where to look in the terminal output |
| --- | --- | --- |
| Recording | 4 seconds, 560 × 168 pixels, 25 frames per second | `duration_s`, `width`, `height`, `average_fps` |
| Purple button | Starts at 72 px, peaks at 266 px, settles at 248 px | `start_px`, `peak_px`, `target_px` |
| Bounce | Goes 18 px beyond the final width | `peak_delta_px` |
| Time to settle | About 640 ms from the start of the movement | `settling_ms` |
| Three-dot button | Moves 88 px right and 0 px vertically | Second component's `translation_xy_px` |

Here, `px` means pixels and `ms` means milliseconds. Check that `reliable` is `true` before using tracking results. At 25 frames per second, frames are 40 milliseconds apart. Timing can vary by a frame.

## Use your own recording

1. Save the video on the computer running UI Motion. Include a brief pause before and after the animation if you can.
2. Copy the file's full path. On Windows, right-click the file and choose **Copy as path**. On macOS, select the file in Finder and press **Option + Command + C**. On Linux, drag the file into a terminal and copy the path that appears.
3. Paste the path into a prompt below. For example, replace `menu.mp4` with `C:\Users\Sam\Videos\menu.mp4` or `/Users/sam/Movies/menu.mp4`. A web link or chat attachment may be inaccessible to a local server.

Supported video files include MP4, MOV, WebM, MKV, AVI, M4V, and GIF, provided FFmpeg can decode them. For screenshot comparisons, use PNG, JPEG, WebP, or BMP.

### Prompts you can copy

Describe the control in plain language. Your assistant can find its coordinates. If you don't know the timestamps, ask it to find the interaction first.

**Understand a transition**

> Use UI Motion on `menu.mp4` from 3 to 6 seconds. Tell me when the menu starts opening, when it settles, and how its size changes. Separate what you measured from what you inferred.

**Recreate the motion in code**

> Measure the expanding button in `toolbar.mp4`. Give me its starting and ending dimensions, movement, timing, and bounce. Then suggest CSS that approximates the motion and include a reduced-motion option.

**Analyze a long recording**

> Find every time the sidebar opens or closes in `walkthrough.mp4`. Scan the whole recording in overlapping sections, then measure each transition. List the times in order and tell me if any part was skipped.

**Check your implementation**

> Compare `reference.png` and `my-version.png` at the same size. Show where the pixels differ. Then compare the opening animation in `reference.mp4` and `my-version.mp4` for timing and travel distance.

**Separate camera movement from button movement**

> The view zooms while the buttons expand in `demo.mp4`. Use stationary text near the toolbar to correct for the zoom. Track the buttons together, split the analysis at camera cuts, and flag any uncertain results.

### Keep replies short

Ask for **“summary only, with reliability warnings”**. The [companion skill](skills/ui-motion/SKILL.md) prefers this mode. It keeps the same measurements and sampling rate while leaving out repeated settings, extra explanations, and per-frame lists. Image comparisons return numbers without the preview.

| What you want | MCP setting | Terminal option |
| --- | --- | --- |
| Compact measurements | `summary_only=true` | `--summary-only` |
| Measurements with context | Leave both options off | No extra flag |
| Individual samples for a detailed curve | `include_samples=true` with summary off | `--include-samples` |

Use one mode at a time. Summary takes priority in MCP. The terminal rejects conflicting flags. Frame and contact-sheet commands always return images.

## Terminal commands

Run the examples from the project folder. For your own files, replace the filename, times, and boxes. Put paths containing spaces in quotes. Times are seconds from the beginning of the recording, so 1 minute 15 seconds is `75`.

### Choose the area to measure

A **region of interest** (ROI) is the rectangle you want the tool to watch. Its four numbers are `left top width height`, in pixels. Start at the top-left corner of the original frame.

For the purple button, `--roi 200 48 72 72` means **200 pixels from the left, 48 from the top, 72 wide, and 72 high**.

- For `motion`, include the entire area the control moves through.
- For `track`, `geometry`, `multi`, and `spring`, fit the box around the control at the **start** of the selected time range. For `multi`, supply one box per control in the order you want to compare them.
- For camera correction, use `--background-roi` around stationary detail outside the animation, such as a row of text. A blank wall or a moving panel is a poor reference.

To find the numbers, save a frame and open it in an image editor that shows selection coordinates and size. Use the original video dimensions from `probe`. The `frame` command can shrink large images. If the saved frame is half the original size, double all four numbers. The tools use the orientation stored in the file, which can differ from what a phone's video player displays.

<details>
<summary><strong>More commands for saving frames, measuring movement, and comparing screenshots</strong></summary>

Run the examples in order. They create PNGs in your current folder. If a file already exists, choose a new output name. The original video stays unchanged.

```sh
# Save the first frame and four snapshots of the opening
ui-motion frame docs/buttons.gif 0 --output closed.png
ui-motion sheet docs/buttons.gif 0 1.2 --count 4 --output opening.png

# Find when pixels change, then follow the moving three-dot button
ui-motion motion docs/buttons.gif 0 2 --summary-only
ui-motion track docs/buttons.gif 0.4 0.8 --roi 288 48 72 72 --summary-only

# Measure the purple button and how far apart the two centers get
ui-motion geometry docs/buttons.gif 0 2 --roi 200 48 72 72 --summary-only
ui-motion spring docs/buttons.gif 0 2 --metric spacing --roi 200 48 72 72 --second-roi 288 48 72 72 --summary-only

# Save the open state and compare it with the closed state
ui-motion frame docs/buttons.gif 1.6 --output open.png
ui-motion compare closed.png open.png --output difference.png
```

Open `opening.png` to see the frames side by side. Open `difference.png` to see the two images and a highlighted difference panel. For numbers alone, run `ui-motion compare closed.png open.png --summary-only`. Both images must have the same pixel dimensions.

For a recording with camera movement, the two commands below assume a stationary, textured area 400 pixels wide and 100 high at the top left. Replace the example boxes with ones from your recording. The first command measures camera motion. The second applies the correction while tracking the control.

```sh
ui-motion camera demo.mp4 0 2 --background-roi 0 0 400 100 --summary-only
ui-motion geometry demo.mp4 0 2 --roi 120 180 64 64 --background-roi 0 0 400 100 --summary-only
```

For all options, use `ui-motion --help` or add `--help` after a command, such as `ui-motion spring --help`.

</details>

## Troubleshooting

| What happened? | What to try |
| --- | --- |
| The terminal cannot find `install.sh` or `install.ps1`. | Extract the ZIP and open the folder that contains the scripts. Run `ls` on macOS or Linux, or `Get-ChildItem` in PowerShell, to check. |
| The terminal cannot find `ui-motion`. | Repeat the temporary path line for [Windows](#windows) or [macOS and Linux](#macos-or-linux). If it still fails, check that installation finished. |
| The installer reports missing software. | See [installation requirements](#installation-requirements). On Windows, reopen PowerShell if a newly installed program isn't found. |
| PowerShell says running scripts is disabled. | Follow your computer's script policy. On a managed device, ask your administrator about running `install.ps1`. |
| `doctor` says ready, but my assistant has no tools. | Run `ui-motion self-test`. If it passes, regenerate the [connection settings](#2-connect-your-ai-assistant). Check the Python command and each argument, approve the server in your app if prompted, then fully restart the app. |
| The assistant sees the skill but cannot measure anything. | The skill provides instructions. Add the MCP connection as well. An assistant without local MCP support can read the PNGs and numbers you generate in the terminal. |
| The tool cannot open my video. | Check the full path, file type, and [allowed folders](#configuration-files-and-folder-access). For WSL, remote machines, and containers, use the path as seen by the server. |
| The time range is too long or the call times out. | Check `max_window_s` in `probe`. Split the recording into shorter sections with at least one frame of overlap. |
| Tracking reports `reliable: false`. | Inspect the first frame, tighten the box, and try a shorter interval without cuts or overlapping controls. If a shape blends into the background, try reducing `--color-tolerance`. |
| The animation looks finished but motion is still detected. | Crop out cursors, video backgrounds, and other controls. Pixel changes and a button settling are different measurements. |

## Tool reference

<details>
<summary><strong>All 12 MCP tools and their terminal equivalents</strong></summary>

| Question | MCP tool | Terminal command |
| --- | --- | --- |
| Is the installation ready? | `health_check` | `doctor` or `health` |
| How long is the video and how big are the frames? | `probe_video` | `probe` |
| What does one moment look like? | `frame_at` | `frame` |
| Can I save a frame as a PNG? | `export_frame` | `frame --output` |
| Can I see several moments together? | `contact_sheet` | `sheet` |
| When do pixels change? | `motion_timeline` | `motion` |
| How far does a fixed-size element move? | `track_component` | `track` |
| How do size, position, and corner radius change? | `track_geometry` | `geometry` |
| Do several controls move together? | `track_multiple_components` | `multi` |
| How far does a control bounce and when does it settle? | `analyze_spring` | `spring` |
| Did the camera pan, rotate, zoom, or cut? | `compensate_camera_motion` | `camera` |
| Which pixels differ between screenshots? | `compare_images` | `compare` |

</details>

<details>
<summary><strong>Timing, precision, and long recordings</strong></summary>

Use the original recording. Find the event with a small contact sheet, then inspect about 0.5–1 second on either side. Contact sheets show up to 16 frames and can miss brief events. For an exhaustive check, scan the entire requested range with overlapping motion windows.

The default sampling rate follows the average source rate, limited to 1–60 frames per second (FPS), with 30 FPS used when unknown. Each analysis call allows up to 600 samples, or 10 seconds at 60 FPS and 20 seconds at 30 FPS. Raising the sample rate above the source rate can duplicate frames.

Motion analysis uses a regular time grid. For an exact frame check, look at `actual_s` from `frame_at` or `frame`. It reports the first decoded frame at or after the requested time, falling back to the last visible frame near the end. Variable frame rates, compression, and repeated frames can affect timing.

By default, `motion` looks for changes of at least 12 gray levels in 0.1% of the selected area. Lower `--threshold` or `--changed-fraction` to catch subtle changes. This can also pick up noise.

</details>

<details>
<summary><strong>Geometry, easing, springs, and camera correction</strong></summary>

- **Rigid motion.** Use `track` for a distinctive control that keeps its appearance and size. Select just the movement when comparing easing curves. Lost samples hold the last known position. Ambiguous or lost matches suppress easing estimates.
- **Filled shapes.** Use `geometry` for one control or `multi` for 2–12. The tracker follows connected areas of similar color. Color tolerance is 1–128 per channel, default 64. Transparent glass, occlusion, and nearly identical controls crossing paths can confuse it. Failed samples omit coordinates. Radius assumes a rounded rectangle. Shape analysis supports up to 16 megapixels and 8192 pixels per side.
- **Spacing.** Group results give center-to-center distances between neighboring boxes in input order. For two horizontally aligned controls, subtract half of each width from that distance to get the edge gap. Group onset is the first sampled change over one pixel in the center or dimensions.
- **Bounce.** Use `spring` for one movement with a resting state at the end. Choose `width`, `height`, `cx` (horizontal center), `cy` (vertical center), `radius`, or `spacing` with `--second-roi`. The target is the median of the last 3–10 samples unless you provide `--target-px`. An unstable estimated endpoint suppresses the result.
- **Settling.** Overshoot and undershoot are percentages of the distance traveled from start to target. In the example, 18 extra pixels divided by 176 pixels of growth gives about 10.2% overshoot. Settling requires at least three final samples within the tolerance band, normally 2% of travel or 1 pixel, whichever is larger. A `null` settling time means the clip didn't establish a steady finish.
- **Camera motion.** Supply `background_roi` to geometry, multi-component, or spring calls to correct the measurements directly. The camera tool's `inverse_affine` maps current coordinates back to the first frame. A lost background match invalidates later corrected measurements. Verify suspected cuts visually and restart after each cut.

A recording can reveal visible motion. Original CSS, physical spring constants, and the event that triggered the animation remain estimates.

</details>

## Setup and maintenance

### Installation requirements

The installer checks for Python 3.10 or newer with `venv` and `ensurepip`, plus FFmpeg and FFprobe. These programs run the analyzer and read video files. If anything is missing, the installer offers to use the following package managers.

| System | Automatic installation uses |
| --- | --- |
| Windows | WinGet from App Installer for Python 3.12 and Gyan.FFmpeg |
| macOS | [Homebrew](https://brew.sh) for Python 3.12 and FFmpeg |
| Linux | APT, DNF, or Pacman. Regular accounts may need `sudo` for system packages. |

If the package manager is missing, install it or the prerequisites separately. The installer uses your configured Python package source for the private environment. Declining a later step leaves previously approved system changes in place.

<details>
<summary><strong>Installation folders and companion skills</strong></summary>

| System | Application folder | Runtime settings |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\Programs\UI Motion MCP\` | `%LOCALAPPDATA%\UI Motion MCP\runtime.json` |
| macOS | `~/Library/Application Support/UI Motion MCP/` | `config/runtime.json` inside the application folder |
| Linux | `~/.local/share/ui-motion-mcp/` | `~/.config/ui-motion-mcp/runtime.json` |

Linux respects absolute `XDG_DATA_HOME` and `XDG_CONFIG_HOME` overrides. After normal installation, you can remove the extracted project folder. Save the sample GIF or your own files elsewhere first. Keep Python and FFmpeg installed.

The installer detects existing client profiles. Run `ui-motion skills` to detect them again or `ui-motion skills --client cursor` to add a specific one. Preview with `--dry-run`. Use `--client all` to include locations that don't exist yet. To skip skill installation, use `--no-skills` on macOS or Linux, or `-NoSkills` in PowerShell.

| App | Skill destination |
| --- | --- |
| Codex, Cursor, Gemini CLI | `~/.agents/skills/ui-motion/SKILL.md` |
| Claude Code | `~/.claude/skills/ui-motion/SKILL.md` |
| VS Code with Copilot | `~/.copilot/skills/ui-motion/SKILL.md` |
| Windsurf | `~/.codeium/windsurf/skills/ui-motion/SKILL.md` |
| Cline | `~/.cline/skills/ui-motion/SKILL.md` |
| Roo Code | `~/.roo/skills/ui-motion/SKILL.md` |
| Claude Desktop | Import and enable `exports/ui-motion.zip` if your account supports custom skills. Repeat after updates. |
| Generic | Import `exports/ui-motion/SKILL.md` if supported. |

`~` means your home folder. The two exports live beside `runtime.json` in an `exports` folder. The installer creates local files and leaves uploading to you. It preserves pre-existing or edited skills and refreshes unchanged managed copies. Shared skill folders can be visible to more than one app.

</details>

### Configuration files and folder access

The configuration helper prints templates for local STDIO clients. App versions and custom profiles can differ. Use your app's actual settings location.

To limit the server to specific existing folders, add `--allow-root` when generating settings. Repeat it for each folder. Use the generated configuration including its environment settings. For example, from the project folder this allows access to the sample folder only.

```sh
ui-motion configure --client codex --allow-root docs
```

The helper resolves the folder to an absolute path and sets `UI_MOTION_ALLOWED_ROOTS` in the generated configuration. The server checks both input and output paths. Without a folder list, it can access supported files allowed by your account. Keep app permissions enabled and only analyze files you have permission to use.

<details>
<summary><strong>Optional helper for JSON settings</strong></summary>

If your app uses strict JSON with a top-level `mcpServers` or `servers` object, you can ask the helper to merge the entry. Confirm the settings path in your app first. For example, for Cursor on macOS or Linux with the standard path, run this command.

```bash
ui-motion configure --client cursor --apply "$HOME/.cursor/mcp.json"
```

The helper previews the addition and asks before writing. It preserves unrelated keys, backs up existing files, and refuses to replace a different `ui-motion` entry. Formatting may change. Keep backups private because they may contain credentials. For Codex TOML or JSON files with comments, merge the printed settings manually.

</details>

### Update, repair, or uninstall

Close connected apps before maintenance and restart them afterward. **Upgrading from 0.2 or 0.3?** [Download the latest release](https://github.com/itsAdeelAlam/ui-motion-mcp/releases/latest/download/ui-motion-mcp.zip) and [run its installer](#1-install-ui-motion) once. The old updater can miss the tracking module or skill. If your app previously pointed directly at `server.py`, replace that entry with the new [connection settings](#2-connect-your-ai-assistant) and retain any folder restrictions.

| Goal | Managed installation command |
| --- | --- |
| Check version | `ui-motion --version` |
| Test all 12 tools with temporary media | `ui-motion self-test` |
| Check or repair the installed copy | `ui-motion install --test` |
| Install a new download | `ui-motion update "/path/to/extracted-folder" --test` |
| Rebuild the same version with compatible dependencies | `ui-motion update --test` |
| Return to the previous retained version | `ui-motion rollback` |
| Preview removal | `ui-motion uninstall --dry-run` |
| Remove after confirmation | `ui-motion uninstall` |

Updates use local source files. The installer keeps one previous version for rollback. Before uninstalling, remove the server entry in each AI app. Uninstall removes managed releases, launchers, and unchanged managed skills. It leaves client settings, shared dependencies, runtime settings, and recordings outside the managed folders alone.

<details>
<summary><strong>For contributors and automated installations</strong></summary>

When publishing a stable release, upload the installer ZIP as `ui-motion-mcp.zip` so the direct download links above keep working. You can also attach a versioned copy.

Development mode keeps the environment and `.runtime.json` in the checkout. Keep that folder. Development mode leaves the managed installation and user skills alone.

```bash
bash install.sh --dev --test
.venv/bin/python configure.py --client codex
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/installed.py
```

On Windows use `.\install.ps1 -Dev -Test` and `.\.venv\Scripts\python.exe`. The installation test uses a disposable profile, installs dependencies, and checks launch, update, rollback, and removal. See the [native test workflow](.github/workflows/test.yml) and [dependency installation workflow](.github/workflows/bootstrap.yml).

For unattended setup after reviewing the changes, use `bash install.sh --yes --test` or `.\install.ps1 -Yes -Test`. To target multiple skills, repeat `--client` or use `-Client codex,claude-code` in PowerShell. Direct Python package installs provide `ui-motion` and `ui-motion-server`. Manage those installations with your Python package manager.

</details>

[Changelog](CHANGELOG.md) · [Companion skill](skills/ui-motion/SKILL.md) · [MIT license](LICENSE)

UI Motion MCP is an independent project. Dependencies retain their own licenses.
