"""Reading Foundry build output: which external functions exist."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .keccak import selector


class ArtifactError(Exception):
    """The build output could not be read."""


@dataclass
class Function:
    name: str
    inputs: List[str]
    state_mutability: str
    contract: str

    @property
    def signature(self) -> str:
        return f"{self.name}({','.join(self.inputs)})"

    @property
    def selector(self) -> str:
        return selector(self.signature)

    @property
    def is_getter(self) -> bool:
        return self.state_mutability in ("view", "pure")


@dataclass
class Contract:
    name: str
    path: str
    functions: List[Function] = field(default_factory=list)

    @property
    def is_dependency(self) -> bool:
        """Built from lib/: a dependency, not the project's own code."""
        return "/lib/" in self.path.replace("\\", "/") or self.path.replace("\\", "/").startswith("lib/")

    @property
    def is_test_contract(self) -> bool:
        """A Foundry test contract, which inherits the forge-std cheatcode surface."""
        names = {function.name for function in self.functions}
        if "IS_TEST" in names or "failed" in names and "IS_TEST" in names:
            return True
        normalised = self.path.replace("\\", "/")
        return "/test/" in normalised or normalised.startswith("test/") or self.name.endswith("Test")


def _type_of(entry: dict) -> str:
    kind = entry.get("type", "")
    if kind == "tuple" or kind.startswith("tuple"):
        inner = ",".join(_type_of(component) for component in entry.get("components", []))
        suffix = kind[len("tuple"):]
        return f"({inner}){suffix}"
    return kind


def load_contracts(out_dir: Path) -> Dict[str, Contract]:
    """Every contract in a Foundry `out` directory that has external functions."""
    if not out_dir.exists():
        raise ArtifactError(
            f"no build output at {out_dir}. Run `forge build` first, or pass --out with the "
            f"directory that holds the artifact JSON files."
        )
    contracts: Dict[str, Contract] = {}
    for artifact in sorted(out_dir.rglob("*.json")):
        try:
            payload = json.loads(artifact.read_text())
        except (OSError, ValueError):
            continue
        abi = payload.get("abi")
        if not isinstance(abi, list):
            continue
        name = payload.get("contractName") or artifact.stem
        functions = []
        for entry in abi:
            if not isinstance(entry, dict) or entry.get("type") != "function":
                continue
            function_name = entry.get("name")
            if not function_name:
                continue
            functions.append(Function(
                name=function_name,
                inputs=[_type_of(item) for item in entry.get("inputs", [])],
                state_mutability=entry.get("stateMutability", ""),
                contract=name,
            ))
        deployed = (payload.get("deployedBytecode") or {}).get("object", "")
        if not deployed or deployed in ("0x", ""):
            # An interface or an abstract contract: there is no code to test.
            continue
        source_path = str(artifact)
        metadata = payload.get("metadata") or {}
        targets = metadata.get("compilationTarget") or {}
        if isinstance(targets, dict) and targets:
            source_path = next(iter(targets))
        else:
            sources = metadata.get("sources") or {}
            if isinstance(sources, dict) and sources:
                source_path = next(iter(sources))
        if functions:
            contracts[name] = Contract(name=name, path=source_path, functions=functions)
    if not contracts:
        raise ArtifactError(
            f"no contract with an ABI found under {out_dir}. Point --out at the directory "
            f"`forge build` writes to, which is `out` unless foundry.toml says otherwise."
        )
    return contracts


def filter_contracts(
    contracts: Dict[str, Contract],
    include_tests: bool = False,
    include_dependencies: bool = False,
) -> Dict[str, Contract]:
    """Drop the contracts that would drown the answer: test contracts and lib/ dependencies."""
    kept = {}
    for name, contract in contracts.items():
        if not include_dependencies and contract.is_dependency:
            continue
        if not include_tests and contract.is_test_contract:
            continue
        kept[name] = contract
    return kept


def find_contract(contracts: Dict[str, Contract], name: Optional[str]) -> List[Contract]:
    if not name:
        return sorted(contracts.values(), key=lambda c: c.name)
    if name in contracts:
        return [contracts[name]]
    matches = [c for key, c in contracts.items() if key.lower() == name.lower()]
    if not matches:
        known = ", ".join(sorted(contracts)[:8])
        raise ArtifactError(f"no contract called {name} in the build output. Known contracts: {known}")
    return matches
