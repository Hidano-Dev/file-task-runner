"""Convert lossless audio to FLAC, capped at 48kHz / 16bit.

Sample rate: above 48kHz it is lowered to 44.1kHz (88.2k, 176.4k, ...) or 48kHz (96k, 192k, ...),
whichever divides it evenly; 48kHz or less is kept. Bit depth is always 16bit.
Dither is applied only when real precision is lost: a 24/32bit file whose samples use no more
than 16 bits (e.g. 16bit material padded by convert2wav_split or a DAW export) and needs no
resampling is converted bit-exactly.

Unity: if `<input>.meta` exists (e.g. `foo.wav.meta`), it is renamed to `<output>.meta`
(`foo.flac.meta`) so the asset GUID carries over. The input file itself is left in place.

Usage: convert2flac.py <input> <output.flac>
"""

import re
import subprocess
import sys
from pathlib import Path

MAX_RATE = 48000


def probe(path: Path) -> tuple[int, str] | None:
    """(sample rate, sample format) of the first audio stream."""
    result = subprocess.run(
        ["ffprobe", "-hide_banner", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=sample_rate,sample_fmt", "-of", "csv=p=0", "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    try:
        fmt, rate = result.stdout.strip().splitlines()[-1].split(",")[:2]
        return int(rate), fmt
    except (IndexError, ValueError):
        return None


def used_bits(path: Path) -> int | None:
    """Bits actually used by the samples (astats "Bit depth" first value), scanning the whole file."""
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
         "-af", "astats=measure_perchannel=none:measure_overall=Bit_depth", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    match = re.search(r"Bit depth:\s*(\d+)/", result.stderr)
    return int(match.group(1)) if match else None


def needs_dither(rate: int, new_rate: int, sample_fmt: str, path: Path) -> bool:
    if new_rate != rate or sample_fmt.startswith(("flt", "dbl")):
        return True
    if sample_fmt.startswith(("u8", "s16")):
        return False
    bits = used_bits(path)
    return bits is None or bits > 16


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
    info = probe(src)
    if info is None:
        print(f"ERROR: no audio stream: {src.name}")
        return 1
    rate, sample_fmt = info
    new_rate = target_rate(rate)
    dither = "triangular" if needs_dither(rate, new_rate, sample_fmt, src) else "none"

    code = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:a:0",
         "-af", f"aresample={new_rate}:osf=s16" + (":dither_method=triangular" if dither != "none" else ""),
         "-sample_fmt", "s16", "-c:a", "flac", "-compression_level", "8", str(dst)],
    ).returncode
    if code != 0:
        dst.unlink(missing_ok=True)
        print(f"ERROR: ffmpeg failed: {src.name}")
        return code

    print(f"Converted: {dst.name}  ({rate}Hz -> {new_rate}Hz / 16bit, dither: {dither})")
    rename_unity_meta(src, dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
