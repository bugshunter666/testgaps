"""Tests for testgaps. No chain, no forge: artifacts and sources are fixtures."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from testgaps import cli
from testgaps.abi import ArtifactError, filter_contracts, find_contract, load_contracts
from testgaps.scan import scan
from testgaps.sources import SourceError, _strip, call_patterns, read_sources


def artifact(name, functions, source="src/Vault.sol", deployed="0x6080"):
    abi = [{"type": "function", "name": fn, "inputs": [{"name": "a", "type": "uint256"}],
            "stateMutability": "nonpayable", "outputs": []} for fn in functions]
    return {
        "contractName": name,
        "abi": abi,
        "deployedBytecode": {"object": deployed},
        "metadata": {"sources": {source: {"keccak256": "0x00"}}},
    }


class TempProject:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp())

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        return path


class AbiTests(unittest.TestCase):
    def test_reads_functions(self):
        project = TempProject()
        project.write("out/Vault.sol/Vault.json", artifact("Vault", ["deposit", "withdraw"]))
        contracts = load_contracts(project.root / "out")
        self.assertIn("Vault", contracts)
        signatures = {f.signature for f in contracts["Vault"].functions}
        self.assertEqual(signatures, {"deposit(uint256)", "withdraw(uint256)"})

    def test_interface_is_skipped(self):
        project = TempProject()
        project.write("out/IThing.sol/IThing.json", artifact("IThing", ["go"], deployed="0x"))
        with self.assertRaises(ArtifactError):
            load_contracts(project.root / "out")

    def test_missing_out_directory_explains_what_to_do(self):
        with self.assertRaises(ArtifactError) as caught:
            load_contracts(Path("/nonexistent/out"))
        self.assertIn("forge build", str(caught.exception))

    def test_dependency_from_lib_is_filtered(self):
        project = TempProject()
        project.write("out/Vault.sol/Vault.json", artifact("Vault", ["deposit"]))
        project.write("out/StdError.sol/stdError.json",
                      artifact("stdError", ["popError"], source="lib/forge-std/src/StdError.sol"))
        loaded = load_contracts(project.root / "out")
        kept = filter_contracts(loaded)
        self.assertIn("Vault", kept)
        self.assertNotIn("stdError", kept)
        self.assertIn("stdError", filter_contracts(loaded, include_dependencies=True))

    def test_test_contract_is_filtered(self):
        project = TempProject()
        project.write("out/Vault.t.sol/VaultTest.json",
                      artifact("VaultTest", ["IS_TEST", "test_deposit"], source="test/Vault.t.sol"))
        loaded = load_contracts(project.root / "out")
        self.assertNotIn("VaultTest", filter_contracts(loaded))
        self.assertIn("VaultTest", filter_contracts(loaded, include_tests=True))

    def test_unknown_contract_name_lists_known_ones(self):
        project = TempProject()
        project.write("out/Vault.sol/Vault.json", artifact("Vault", ["deposit"]))
        contracts = load_contracts(project.root / "out")
        with self.assertRaises(ArtifactError) as caught:
            find_contract(contracts, "Nope")
        self.assertIn("Vault", str(caught.exception))


class SourceTests(unittest.TestCase):
    def test_comments_do_not_count_as_calls(self):
        stripped = _strip("// vault.withdraw(1)\n/* vault.deposit(1) */\nrun();")
        self.assertNotIn("withdraw", stripped)
        self.assertNotIn("deposit", stripped)

    def test_strings_do_not_count_as_calls(self):
        stripped = _strip('emit Log("vault.withdraw(1)");')
        self.assertNotIn("withdraw", stripped)

    def test_call_options_pattern(self):
        patterns = call_patterns("deposit")
        text = "vault.deposit{value: 1 ether}();"
        self.assertTrue(any(__import__("re").search(p, text) for p in patterns))

    def test_super_call_pattern(self):
        patterns = call_patterns("deposit")
        text = "super.deposit();"
        self.assertTrue(any(__import__("re").search(p, text) for p in patterns))

    def test_missing_sources_explains_what_to_do(self):
        with self.assertRaises(SourceError) as caught:
            read_sources([Path("/nonexistent/tests")])
        self.assertIn("--sources", str(caught.exception))


class ScanTests(unittest.TestCase):
    def contracts(self):
        project = TempProject()
        project.write("out/Vault.sol/Vault.json", artifact("Vault", ["deposit", "withdraw", "rescue"]))
        return list(load_contracts(project.root / "out").values())

    def test_uncalled_function_is_a_gap(self):
        report = scan(self.contracts(), "vault.deposit(1);\nvault.withdraw(1);")
        self.assertEqual([gap.signature for gap in report.gaps], ["rescue(uint256)"])
        self.assertEqual(report.covered, 2)
        self.assertEqual(report.functions, 3)
        self.assertEqual(report.coverage_percent, 66.7)

    def test_selector_in_a_low_level_call_counts(self):
        report = scan(self.contracts(), "vault.call(abi.encodeWithSelector(0x12345678));")
        # nothing named, but the selector of rescue(uint256) is not that constant
        self.assertEqual(len(report.gaps), 3)

    def test_exclude_removes_a_known_gap(self):
        report = scan(self.contracts(), "vault.deposit(1);", exclude={"rescue"})
        self.assertEqual([gap.signature for gap in report.gaps], ["withdraw(uint256)"])
        self.assertEqual([gap.signature for gap in report.excluded], ["rescue(uint256)"])

    def test_json_shape(self):
        payload = scan(self.contracts(), "vault.deposit(1);").as_dict()
        self.assertEqual(payload["functions"], 3)
        self.assertEqual(payload["uncovered"], 2)
        self.assertIn("signature", payload["gaps"][0])


class CliTests(unittest.TestCase):
    def project(self, source_text="vault.deposit(1);"):
        project = TempProject()
        project.write("out/Vault.sol/Vault.json", artifact("Vault", ["deposit", "withdraw"]))
        project.write("test/Vault.t.sol", source_text)
        return project

    def run_cli(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(argv)
        return code, out.getvalue()

    def test_lists_the_gap(self):
        project = self.project()
        code, out = self.run_cli(["--out", str(project.root / "out"),
                                  "--sources", str(project.root / "test")])
        self.assertEqual(code, 0)
        self.assertIn("withdraw(uint256)", out)

    def test_fail_under_exits_one(self):
        project = self.project()
        code, out = self.run_cli(["--out", str(project.root / "out"),
                                  "--sources", str(project.root / "test"),
                                  "--fail-under", "100"])
        self.assertEqual(code, 1)
        self.assertIn("below the 100.0% required", out)

    def test_json_output(self):
        project = self.project()
        code, out = self.run_cli(["--out", str(project.root / "out"),
                                  "--sources", str(project.root / "test"), "--json"])
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["uncovered"], 1)
        self.assertTrue(payload["ok"])

    def test_missing_out_exits_two(self):
        code, _ = self.run_cli(["--out", "/nonexistent/out", "--sources", "/tmp"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
