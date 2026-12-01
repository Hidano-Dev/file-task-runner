"""Ask a task's `params` once per run (or take them from `--param NAME=VALUE`)."""

from __future__ import annotations

from collections.abc import Callable

from .config import Param, Task


class ParamError(Exception):
    pass


def parse_cli(task: Task, items: list[str]) -> dict[str, str]:
    """`["size=512"]` -> `{"size": "512"}`, checked against the task's params."""
    known = {p.name: p for p in task.params}
    values = {}
    for item in items:
        name, sep, value = item.partition("=")
        if not sep:
            raise ParamError(f"--param expects NAME=VALUE: {item!r}")
        param = known.get(name)
        if param is None:
            names = ", ".join(known) or "none"
            raise ParamError(f"task '{task.name}' has no param '{name}' (params: {names})")
        if not param.accepts(value):
            raise ParamError(f"invalid value for {name}: {value!r}")
        values[name] = value
    return values


def ask(
    param: Param,
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] = print,
) -> str | None:
    """Ask until a valid value is given. Empty input takes the default. None = cancelled."""
    input_fn = input_fn or input
    suffix = f" [{param.default}]" if param.default is not None else ""
    while True:
        try:
            answer = input_fn(f"{param.prompt}{suffix}: ")
        except (EOFError, KeyboardInterrupt):
            return None
        value = answer.strip().lstrip("﻿")
        if not value and param.default is not None:
            return param.default
        if value and param.accepts(value):
            return value
        print_fn(f"  invalid value: {value!r}")


def resolve(
    task: Task,
    given: dict[str, str],
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] = print,
) -> dict[str, str] | None:
    """All param values, asking for the ones not given. None = cancelled."""
    values = dict(given)
    for param in task.params:
        if param.name in values:
            continue
        value = ask(param, input_fn, print_fn)
        if value is None:
            return None
        values[param.name] = value
    return values
