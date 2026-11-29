"""Split a stereo audio stream into two mono wav files (left / right), without quality loss.

Any file with a stereo audio stream is accepted (wav, flac, mp3, mp4, ...). The wav sample format
follows the decoded source: 16bit stays 16bit, 24bit stays 24bit, float stays float.
Files without a stereo audio stream are skipped.

Usage: split_channels.py <input> <left.wav> <right.wav>
"""

import subprocess
import sys
from pathlib import Path

from file_task_runner.executor import SKIP_EXIT_CODE

# Decoded sample format (planar suffix stripped) -> wav codec.
WAV_CODECS = {"u8": "pcm_u8", "s16": "pcm_s16le", "flt": "pcm_f32le", "dbl": "pcm_f64le"}


def probe(path: Path) -> tuple[int, str, int] | None:
    """(channels, sample format, bits per raw sample) of the first audio stream."""
    result = subprocess.run(
        ["ffprobe", "-hide_banner", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=channels,sample_fmt,bits_per_raw_sample", "-of", "csv=p=0",
         "-i", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    lines = result.stdout.strip().splitlines()
    if not lines:
        return None
    fmt, channels, bits = (lines[-1].split(",") + ["", "", ""])[:3]
    try:
        return int(channels), fmt.rstrip("p"), int(bits) if bits.isdigit() else 0
    except ValueError:
        return None


def wav_codec(sample_fmt: str, bits: int) -> str:
    if sample_fmt == "s32":
        return "pcm_s24le" if bits == 24 else "pcm_s32le"
    return WAV_CODECS.get(sample_fmt, "pcm_f32le")


def main() -> int:
    src, left, right = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    info = probe(src)
    if info is None:
        print(f"Skip: no audio stream: {src.name}")
        return SKIP_EXIT_CODE
    channels, sample_fmt, bits = info
    if channels != 2:
        print(f"Skip: not stereo ({channels} channel(s)): {src.name}")
        return SKIP_EXIT_CODE

    codec = wav_codec(sample_fmt, bits)
    code = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:a:0",
         "-af", "pan=mono|c0=c0", "-c:a", codec, str(left),
         "-map", "0:a:0", "-af", "pan=mono|c0=c1", "-c:a", codec, str(right)],
    ).returncode
    if code != 0:
        left.unlink(missing_ok=True)
        right.unlink(missing_ok=True)
        print(f"ERROR: ffmpeg failed: {src.name}")
        return code
    print(f"Split: {left.name} / {right.name}  ({codec})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
