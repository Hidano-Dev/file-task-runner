"""Check that the external commands a task `requires` are on PATH, with install hints."""

from __future__ import annotations

import shutil

FFMPEG_HINT = {
    # The full build includes the HAP encoder (libsnappy); the essentials build does not.
    "windows": "winget install Gyan.FFmpeg",
    "macos": "brew install ffmpeg",
}
HINTS: dict[str, dict[str, str]] = {
    "ffmpeg": FFMPEG_HINT,
    "ffprobe": FFMPEG_HINT,
    "claude": {"windows": "see https://claude.com/claude-code", "macos": "see https://claude.com/claude-code"},
}


def missing(commands: tuple[str, ...]) -> list[str]:
    return [c for c in commands if shutil.which(c) is None]


def help_lines(commands: list[str], os_name: str) -> list[str]:
    lines = [f"required command(s) not found on PATH: {', '.join(commands)}"]
    hints = dict.fromkeys(HINTS[c][os_name] for c in commands if os_name in HINTS.get(c, {}))
    lines += [f"  install: {hint}" for hint in hints]
    lines.append("  If it is already installed, add its folder to PATH.")
    if os_name == "windows":
        # Send To inherits Explorer's environment, which only sees PATH changes after a restart.
        lines.append("  After changing PATH, sign out and back in (or restart Explorer) before using Send To.")
    return lines
