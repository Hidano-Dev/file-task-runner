"""Post-run steps for succeeded jobs: carry Unity `.meta` files over to the output
(task key `rename_meta`) and delete the input files (task key `delete_source`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .colors import YELLOW, color
from .plan import Job

ASK = "ask"
YES = "yes"
NO = "no"

MAX_LISTED = 20


def meta_of(path: Path) -> Path:
    """Unity's metadata file for `path` (`foo.wav` -> `foo.wav.meta`)."""
    return path.with_name(path.name + ".meta")


def meta_renames(jobs: list[Job], index: int = 0) -> tuple[list[tuple[Path, Path]], list[Path]]:
    """(src.meta, out.meta) pairs moving each job's input .meta to its `index`-th output, and
    the metas that cannot be moved there because that output already has one."""
    pairs, blocked = [], []
    for job in jobs:
        if len(job.outputs) <= index or not job.outputs[index].exists():
            continue
        meta = meta_of(job.path)
        if not meta.is_file():
            continue
        new_meta = meta_of(job.outputs[index])
        if new_meta.exists():
            blocked.append(meta)
        else:
            pairs.append((meta, new_meta))
    return pairs, blocked


def deletable(jobs: list[Job]) -> list[Path]:
    """Inputs of succeeded jobs whose outputs all exist (never delete without a result,
    so jobs with no output at all never qualify)."""
    return [job.path for job in jobs
            if job.path.exists() and job.targets and all(t.exists() for t in job.targets)]


def ask_yes_skip(
    title: str,
    lines: list[str],
    yes_label: str,
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] = print,
) -> bool:
    input_fn = input_fn or input
    print_fn("")
    print_fn(color(title, YELLOW))
    for line in lines[:MAX_LISTED]:
        print_fn(f"  {line}")
    if len(lines) > MAX_LISTED:
        print_fn(f"  ... and {len(lines) - MAX_LISTED} more")
    while True:
        try:
            answer = input_fn(f"[Y]es, {yes_label} / [S]kip: ")
        except (EOFError, KeyboardInterrupt):
            return False
        key = answer.strip().lstrip("﻿").lower()[:1]
        if key in ("y", "s"):
            return key == "y"


def ask_rename_metas(pairs: list[tuple[Path, Path]], input_fn=None, print_fn=print) -> bool:
    return ask_yes_skip(f"Rename {len(pairs)} Unity .meta file(s) to follow the output?",
                        [f"{src.name} -> {dst.name}" for src, dst in pairs],
                        "rename (keep GUIDs)", input_fn, print_fn)


def ask_delete(paths: list[Path], input_fn=None, print_fn=print) -> bool:
    has_meta = any(meta_of(p).is_file() for p in paths)
    title = f"Delete {len(paths)} source file(s)" + (" and their .meta" if has_meta else "") + "?"
    return ask_yes_skip(title, [str(p) for p in paths], "delete", input_fn, print_fn)


def rename_metas(pairs: list[tuple[Path, Path]], print_fn: Callable[[str], None] = print) -> None:
    done = 0
    for src, dst in pairs:
        try:
            src.rename(dst)
        except OSError as e:
            print_fn(f"  could not rename {src}: {e}")
            continue
        done += 1
    print_fn(f"Renamed {done} .meta file(s).")


def delete_sources(paths: list[Path], print_fn: Callable[[str], None] = print) -> list[Path]:
    """Delete the inputs, plus their `.meta` (Unity would orphan it once the asset is gone)."""
    deleted = []
    for path in paths:
        try:
            path.unlink()
            meta_of(path).unlink(missing_ok=True)
        except OSError as e:
            print_fn(f"  could not delete {path}: {e}")
            continue
        deleted.append(path)
    print_fn(f"Deleted {len(deleted)} source file(s).")
    return deleted
