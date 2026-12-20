"""The test sources, with comments and string literals removed."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List


class SourceError(Exception):
    """No test sources were found to read."""


def _strip(source: str) -> str:
    """Remove comments and string literals so a mention is not mistaken for a call."""
    out = []
    index = 0
    length = len(source)
    while index < length:
        char = source[index]
        two = source[index:index + 2]
        if two == "//":
            end = source.find("\n", index)
            index = length if end == -1 else end
            continue
        if two == "/*":
            end = source.find("*/", index + 2)
            index = length if end == -1 else end + 2
            continue
        if char in ('"', "'"):
            quote = char
            index += 1
            while index < length and source[index] != quote:
                index += 2 if source[index] == "\\" else 1
            index += 1
            out.append(" ")
            continue
        out.append(char)
        index += 1
    return "".join(out)


def read_sources(directories: List[Path]) -> str:
    """Every .sol file under the given directories, joined and stripped."""
    files: List[Path] = []
    for directory in directories:
        if not directory.exists():
            continue
        files.extend(sorted(directory.rglob("*.sol")))
    if not files:
        looked = ", ".join(str(d) for d in directories) or "(nothing)"
        raise SourceError(
            f"no .sol files found in {looked}. Pass --sources with the directories that hold the "
            f"tests, for example --sources test script."
        )
    return "\n".join(_strip(path.read_text(errors="replace")) for path in files)


def call_patterns(function_name: str) -> List[str]:
    """The ways a test calls a function by name, including call options and super."""
    name = re.escape(function_name)
    return [
        rf"\.\s*{name}\s*\(",
        rf"\.\s*{name}\s*\{{",
        rf"\bsuper\s*\.\s*{name}\s*\(",
    ]
