"""Convert lossless audio to FLAC, capped at 48kHz / 16bit.

Sample rate: above 48kHz it is lowered to 44.1kHz (88.2k, 176.4k, ...) or 48kHz (96k, 192k, ...),
whichever divides it evenly; 48kHz or less is kept. Bit depth is always 16bit (dithered).

Unity: if `<input>.meta` exists (e.g. `foo.wav.meta`), it is renamed to `<output>.meta`
(`foo.flac.meta`) so the asset GUID carries over. The input file itself is left in place.

Usage: convert2flac.py <input> <output.flac>
"""

import subprocess
import sys
from pathlib import Path

MAX_RATE = 48000


def probe_sample_rate(path: Path) -> int | None:
    result = subprocess.run(
        ["ffprobe", "-hide_banner", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=sample_rate", "-of", "default=nw=1:nk=1", "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        return int(result.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return None


def target_rate(rate: int) -> int:
    if rate <= MAX_RATE:
        return rate
    return 44100 if rate % 44100 == 0 else MAX_RATE


def rename_unity_meta(src: Path, dst: Path) -> None:
    meta = src.with_name(src.name + ".meta")
    if not meta.is_file():
        return
    new_meta = dst.with_name(dst.name + ".meta")
    if new_meta.exists():
        print(f"WARN: {new_meta.name} already exists, {meta.name} was not renamed")
        return
    meta.rename(new_meta)
    print(f"Meta: {meta.name} -> {new_meta.name}")


def main() -> int:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    rate = probe_sample_rate(src)
    if rate is None:
        print(f"ERROR: no audio stream: {src.name}")
        return 1
    new_rate = target_rate(rate)

    code = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:a:0",
         "-af", f"aresample={new_rate}:osf=s16:dither_method=triangular",
         "-sample_fmt", "s16", "-c:a", "flac", "-compression_level", "8", str(dst)],
    ).returncode
    if code != 0:
        dst.unlink(missing_ok=True)
        print(f"ERROR: ffmpeg failed: {src.name}")
        return code

    print(f"Converted: {dst.name}  ({rate}Hz -> {new_rate}Hz / 16bit)")
    rename_unity_meta(src, dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
