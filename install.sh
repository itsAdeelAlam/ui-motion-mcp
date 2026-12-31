#!/usr/bin/env bash
# Bootstrap for Linux and macOS. No packages or files change without approval.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
DRY=0; YES=0; ARGS=()
while (($#)); do
  arg="$1"; shift
  case "$arg" in
    --dry-run) DRY=1; ARGS+=("$arg");;
    --client)
      [[ $# -ge 1 ]] || { echo "--client needs a name" >&2; exit 2; }
      ARGS+=("$arg" "$1"); shift;;
    --client=*|--no-skills) ARGS+=("$arg");;
    --yes) YES=1; ARGS+=("$arg");;
    --help|-h) echo "Usage: bash install.sh [--dry-run] [--yes] [--test] [--dev] [--client NAME | --no-skills]"; exit 0;;
    --test|--dev) ARGS+=("$arg");;
    *) echo "Unknown option: $arg" >&2; exit 2;;
  esac
done
find_python() {
  local p fallback=""
  for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$p" >/dev/null && "$p" -I -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
      if "$p" -I -c 'import venv, ensurepip' >/dev/null 2>&1; then
        command -v "$p"; return 0
      fi
      if [[ -z "$fallback" ]]; then fallback="$(command -v "$p")"; fi
    fi
  done
  if [[ -n "$fallback" ]]; then printf '%s\n' "$fallback"; return 0; fi
  return 1
}
approve() {
  if ((DRY)); then echo "DRY RUN: no changes made."; return 1; fi
  if ((YES)); then echo "Approved with --yes."; return 0; fi
  [[ -t 0 ]] || { echo "Interactive approval is required (or use --yes explicitly)." >&2; return 1; }
  local answer
  read -r -p "$1 [y/N] " answer || return 1
  [[ "$answer" == [yY] || "$answer" == [yY][eE][sS] ]]
}
OS="$(uname -s)"
if [[ "$OS" == Darwin ]]; then
  BREW="$(command -v brew || true)"
  if [[ -z "$BREW" ]]; then
    for candidate in /opt/homebrew/bin/brew /usr/local/bin/brew; do
      if [[ -x "$candidate" ]]; then BREW="$candidate"; break; fi
    done
  fi
  # Also find an earlier install from a shell without Homebrew's shellenv.
  if [[ -n "$BREW" ]]; then
    prefix="${BREW%/bin/brew}"
    export PATH="$PATH:$prefix/opt/python@3.12/bin:$prefix/opt/ffmpeg/bin"
  fi
fi
PY="$(find_python || true)"
NEED_PY=0; NEED_VENV=0; NEED_FFMPEG=0
[[ -n "$PY" ]] || NEED_PY=1
if [[ -z "$PY" ]] || ! "$PY" -I -c 'import venv, ensurepip' >/dev/null 2>&1; then NEED_VENV=1; fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then NEED_FFMPEG=1; fi
echo "UI Motion MCP — local installer"
echo "Python 3.10+: ${PY:-missing}; venv: $([[ $NEED_VENV == 0 ]] && echo available || echo missing)"
echo "FFmpeg/FFprobe: $([[ $NEED_FFMPEG == 0 ]] && echo available || echo missing)"
if ((NEED_PY || NEED_VENV || NEED_FFMPEG)); then
  PKGS=(); INSTALL=(); UPDATE=(); ELEVATE=()
  if [[ "$OS" == Darwin ]]; then
    if [[ -z "$BREW" ]]; then
      echo "Install Homebrew from https://brew.sh or install Python/FFmpeg manually, then rerun." >&2
      exit 1
    fi
    ((NEED_PY || NEED_VENV)) && PKGS+=(python@3.12)
    ((NEED_FFMPEG)) && PKGS+=(ffmpeg)
    INSTALL=("$BREW" install "${PKGS[@]}")
  elif [[ "$OS" == Linux ]]; then
    if ((EUID != 0)); then ELEVATE=(sudo); fi
    if command -v apt-get >/dev/null; then
      ((NEED_PY)) && PKGS+=(python3)
      ((NEED_VENV)) && PKGS+=(python3-venv)
      ((NEED_FFMPEG)) && PKGS+=(ffmpeg)
      # Minimal images can lack the trust store pip needs for HTTPS.
      [[ -s /etc/ssl/certs/ca-certificates.crt ]] || PKGS+=(ca-certificates)
      UPDATE=(${ELEVATE[@]+"${ELEVATE[@]}"} apt-get update)
      INSTALL=(${ELEVATE[@]+"${ELEVATE[@]}"} apt-get install -y "${PKGS[@]}")
    elif command -v dnf >/dev/null; then
      ((NEED_PY)) && PKGS+=(python3)
      ((NEED_VENV)) && PKGS+=(python3-pip)
      ((NEED_FFMPEG)) && PKGS+=(ffmpeg-free)
      INSTALL=(${ELEVATE[@]+"${ELEVATE[@]}"} dnf install -y "${PKGS[@]}")
    elif command -v pacman >/dev/null; then
      ((NEED_PY)) && PKGS+=(python)
      ((NEED_VENV)) && PKGS+=(python-pip)
      ((NEED_FFMPEG)) && PKGS+=(ffmpeg)
      INSTALL=(${ELEVATE[@]+"${ELEVATE[@]}"} pacman -S --needed --noconfirm "${PKGS[@]}")
    else
      echo "Unsupported package manager. Install Python 3.10+ with venv and FFmpeg manually." >&2; exit 1
    fi
    if ((EUID != 0)) && ! command -v sudo >/dev/null; then
      echo "Missing sudo. Ask an administrator to install the listed dependencies." >&2; exit 1
    fi
  else
    echo "Unsupported OS. On Windows use install.ps1." >&2; exit 1
  fi
  echo "Proposed system-package operations (may request administrator privileges):"
  if [[ -n "${UPDATE[*]-}" ]]; then printf ' %q' "${UPDATE[@]}"; printf '\n'; fi
  printf ' %q' "${INSTALL[@]}"; printf '\n'
  if ! approve "Install missing system dependencies?"; then
    if ((DRY)); then echo "Next phase would prepare a private per-user environment (--dev uses this folder)."; exit 0; fi
    echo "System installation declined. No system changes made."; exit 0
  fi
  if [[ -n "${UPDATE[*]-}" ]]; then "${UPDATE[@]}"; fi
  "${INSTALL[@]}"
  if [[ "$OS" == Darwin ]]; then
    if ((NEED_PY || NEED_VENV)); then
      python_prefix="$("$BREW" --prefix python@3.12)"
      export PATH="$python_prefix/libexec/bin:$PATH"
    fi
    if ((NEED_FFMPEG)); then
      ffmpeg_prefix="$("$BREW" --prefix ffmpeg)"
      export PATH="$ffmpeg_prefix/bin:$PATH"
    fi
  fi
  hash -r
  PY="$(find_python || true)"
  if [[ -z "$PY" ]] || ! "$PY" -I -c 'import venv, ensurepip' >/dev/null 2>&1 ||
     ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    echo "Dependencies still missing. Check package versions/PATH; rerun after correcting them." >&2; exit 1
  fi
fi
exec "$PY" -I installer.py ${ARGS[@]+"${ARGS[@]}"}
