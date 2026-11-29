"""Optionally delete the input files of jobs that succeeded (task key `delete_source`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .colors import YELLOW, color
from .plan import Job

ASK = "ask"
YES = "yes"
NO = "no"

MAX_LISTED = 20


def deletable(jobs: list[Job]) -> list[Path]:
    """Inputs of succeeded jobs whose outputs all exist (never delete without a result)."""
    return [job.path for job in jobs if job.path.exists() and all(t.exists() for t in job.targets)]


def ask_delete(
    paths: list[Path],
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] = print,
) -> bool:
    input_fn = input_fn or input
    print_fn("")
    print_fn(color(f"Delete {len(paths)} source file(s)?", YELLOW))
    for path in paths[:MAX_LISTED]:
        print_fn(f"  {path}")
    if len(paths) > MAX_LISTED:
        print_fn(f"  ... and {len(paths) - MAX_LISTED} more")
    while True:
        try:
            answer = input_fn("[Y]es, delete / [S]kip (keep them): ")
        except (EOFError, KeyboardInterrupt):
            return False
        key = answer.strip().lstrip("﻿").lower()[:1]
        if key in ("y", "s"):
            return key == "y"


def delete_sources(paths: list[Path], print_fn: Callable[[str], None] = print) -> list[Path]:
    deleted = []
    for path in paths:
        try:
            path.unlink()
        except OSError as e:
            print_fn(f"  could not delete {path}: {e}")
            continue
        deleted.append(path)
    print_fn(f"Deleted {len(deleted)} source file(s).")
    return deleted
