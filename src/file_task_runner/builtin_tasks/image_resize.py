"""Resize an image with ffmpeg to the size asked at run time.

Size (env RUNNER_PARAM_SIZE): `N` for N x N, or `WxH`.

Usage: image_resize.py <image> <output>
"""

import os
import subprocess
import sys


def scale_arg(size: str) -> str:
    """`1024` -> `1024:1024`, `1920x1080` -> `1920:1080`."""
    w, _, h = size.lower().partition("x")
    return f"{w}:{h or w}"


def main() -> int:
    src, dst = sys.argv[1], sys.argv[2]
    size = os.environ.get("RUNNER_PARAM_SIZE", "1024")
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", src,
                           "-vf", f"scale={scale_arg(size)}", dst]).returncode


if __name__ == "__main__":
    sys.exit(main())
