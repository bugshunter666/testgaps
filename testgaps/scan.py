"""Which external functions the tests never call."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from .abi import Contract, Function


@dataclass
class Gap:
    contract: str
    signature: str
    selector: str
    state_mutability: str

    @property
    def is_getter(self) -> bool:
        return self.state_mutability in ("view", "pure")

    def as_dict(self) -> dict:
        return {
            "contract": self.contract,
            "signature": self.signature,
            "selector": self.selector,
            "state_mutability": self.state_mutability,
        }


@dataclass
class Report:
    contracts: int
    functions: int
    covered: int
    gaps: List[Gap] = field(default_factory=list)
    excluded: List[Gap] = field(default_factory=list)

    @property
    def uncovered(self) -> int:
        return len(self.gaps)

    @property
    def coverage_percent(self) -> float:
        if not self.functions:
            return 100.0
        return round(100.0 * self.covered / self.functions, 1)

    def as_dict(self) -> dict:
        return {
            "contracts": self.contracts,
            "functions": self.functions,
            "covered": self.covered,
            "uncovered": self.uncovered,
            "coverage_percent": self.coverage_percent,
            "gaps": [gap.as_dict() for gap in self.gaps],
            "excluded": [gap.as_dict() for gap in self.excluded],
        }


def _called(function: Function, sources: str, selectors_in_source: Set[str]) -> bool:
    from .sources import call_patterns

    for pattern in call_patterns(function.name):
        if re.search(pattern, sources):
            return True
    # A low level call encodes the selector instead of naming the function.
    if function.selector.lower() in selectors_in_source:
        return True
    return False


def _selectors_in(sources: str) -> Set[str]:
    return {"0x" + match.lower() for match in re.findall(r"0x([0-9a-fA-F]{8})\b", sources)}


def scan(
    contracts: List[Contract],
    sources: str,
    exclude: Optional[Set[str]] = None,
) -> Report:
    excluded_names = {name.lower() for name in (exclude or set())}
    selectors_in_source = _selectors_in(sources)
    gaps: List[Gap] = []
    excluded: List[Gap] = []
    total = 0
    covered = 0

    for contract in contracts:
        for function in contract.functions:
            total += 1
            gap = Gap(
                contract=contract.name,
                signature=function.signature,
                selector=function.selector,
                state_mutability=function.state_mutability,
            )
            if _called(function, sources, selectors_in_source):
                covered += 1
                continue
            if function.name.lower() in excluded_names or function.signature.lower() in excluded_names:
                excluded.append(gap)
                continue
            gaps.append(gap)

    return Report(contracts=len(contracts), functions=total, covered=covered, gaps=gaps, excluded=excluded)
