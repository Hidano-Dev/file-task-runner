"""Convert a video to HAP (Hap 1 / DXT1, no alpha) in a .mov.

Resolution and frame rate are kept and audio streams are copied as is (HAP itself has no
bitrate setting). HAP needs width and height in multiples of 4: other sizes get black pixels
added on the right / bottom instead of being scaled.

Unity `.meta` renaming and input deletion are done by the runner afterwards (rename_meta /
delete_source in tasks.toml).

Usage: convert_hap.py <input> <output.mov>
"""

import subprocess
import sys
from pathlib import Path

HAP_HELP = (
    "ERROR: this ffmpeg has no HAP encoder (needs a build with libsnappy).\n"
    "  Install a full build, e.g. `winget install Gyan.FFmpeg` (Windows) / `brew install ffmpeg` (macOS),\n"
    "  or download one from https://www.gyan.dev/ffmpeg/builds/ (ffmpeg-release-full)."
)


def has_hap_encoder() -> bool:
    result = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    return any(line.split()[1:2] == ["hap"] for line in result.stdout.splitlines())


def video_size(path: Path) -> tuple[int, int] | None:
    result = subprocess.run(
        ["ffprobe", "-hide_banner", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        width, height = result.stdout.strip().splitlines()[0].split(",")[:2]
        return int(width), int(height)
    except (IndexError, ValueError):
        return None


def main() -> int:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if not has_hap_encoder():
        print(HAP_HELP)
        return 1
    size = video_size(src)
    if size is None:
        print(f"ERROR: no video stream: {src.name}")
        return 1
    width, height = size
    padded = (-(-width // 4) * 4, -(-height // 4) * 4)
    vf = ["-vf", f"pad={padded[0]}:{padded[1]}:0:0:black"] if padded != size else []

    code = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
         "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0", *vf,
         "-c:v", "hap", "-format", "hap", "-c:a", "copy", str(dst)],
    ).returncode
    if code != 0:
        dst.unlink(missing_ok=True)
        print(f"ERROR: ffmpeg failed: {src.name}")
        return code

    note = f"  (padded {width}x{height} -> {padded[0]}x{padded[1]})" if vf else ""
    print(f"Converted: {dst.name}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
