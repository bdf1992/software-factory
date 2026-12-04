"""Factory unit tests. Classes named R1-R6 reproduce the findings of the first external review."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory import corpus, parity, sandbox
from factory import __main__ as cli, agent
from factory.accept import accept, sha, source_digest

ROW = "J1|4|100|1.00|2.00|0.10|0.75|3.85|5.39"
JOB = "id=J1;qty=500;fw=3.5;fh=2;sw=19;sh=13;stock=42.5;cf=4;cb=0;bleed=0.125;mr=15;rate=85.3;sph=6000;spoil=3;markup=40;rush=0;cuts=4"


def approval(diff, **over):
    e = {"input_sha": diff["input_sha"], "field": diff["field"], "legacy": diff["legacy"], "modern": diff["modern"],
         "reason": "one-cent decimal correction", "approved_by": "product owner", "date": "2027-01-15"}
    e.update(over)
    return e


class ParityAccounting(unittest.TestCase):
    def test_every_field_difference_is_recorded_with_its_unit(self):
        d = parity.compare([JOB], [ROW], ["J1|4|100|1.00|2.01|0.10|0.75|3.86|5.40"])
        self.assertEqual({x["field"] for x in d}, {"press", "subtotal", "total"})
        self.assertEqual({x["unit"] for x in d}, {"press", "money", "total"})

    def test_error_versus_value_is_a_divergence(self):
        d = parity.compare([JOB], ["J1|ERROR|does_not_fit"], ["J1|1|10|0.10|0.20|0.01|0.00|0.31|35.00"])
        self.assertTrue(any(x["field"] == "error" for x in d))


class R2_ApprovalCoversOnlyTheExactChange(unittest.TestCase):
    def setUp(self):
        self.diff = parity.compare([JOB], ["J1|4|100|1.00|25.00|0.10|0.75|3.85|5.39"],
                                   ["J1|4|100|1.00|25.01|0.10|0.75|3.85|5.39"])[0]

    def test_the_reviewers_counterexample_is_now_unexplained(self):
        reg = [approval(self.diff)]
        later = dict(self.diff, modern="999999.00")
        self.assertEqual(parity.unexplained([later], reg), [later])
        self.assertEqual(parity.unexplained([self.diff], reg), [])

    def test_approval_is_bound_to_the_input_not_the_job_id(self):
        other_input = dict(self.diff, input_sha=parity.input_sha(JOB.replace("qty=500", "qty=501")))
        self.assertEqual(parity.unexplained([other_input], [approval(self.diff)]), [other_input])

    def test_register_entries_must_carry_reason_approver_and_date(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.json"
            for bad in ({k: v for k, v in approval(self.diff).items() if k != "approved_by"},
                        approval(self.diff, reason=" "), approval(self.diff, date="soon")):
                p.write_text(json.dumps({"approved": [bad]}))
                with self.assertRaises(ValueError):
                    parity.load_register(p)

    def test_job_ids_name_the_same_input_at_every_corpus_size(self):
        small = {l.split(";")[0]: l for l in corpus.generate(2000)}
        large = {l.split(";")[0]: l for l in corpus.generate(5000)}
        self.assertEqual([k for k in small if k in large and small[k] != large[k]], [])


class R5_EvidenceIsValidatedBeforeAgreement(unittest.TestCase):
    def test_two_empty_streams_are_invalid_evidence(self):
        problems = parity.validate("legacy", [JOB], []) + parity.validate("modern", [JOB], [])
        s = parity.summarize([], [], 1, problems)
        self.assertTrue(problems)
        self.assertTrue(parity.verdict(s).startswith("FAIL"))

    def test_extra_field_is_rejected(self):
        self.assertTrue(parity.validate("modern", [JOB], [ROW + "|unexpected"]))

    def test_wrong_job_identity_or_order_is_rejected(self):
        self.assertTrue(parity.validate("modern", [JOB], [ROW.replace("J1", "J2", 1)]))

    def test_malformed_values_and_unknown_errors_are_rejected(self):
        self.assertTrue(parity.validate("modern", [JOB], ["J1|4|100|1.00|inf|0.10|0.75|3.85|5.39"]))
        self.assertTrue(parity.validate("modern", [JOB], ["J1|ERROR|exploded"]))

    def test_a_well_formed_row_is_accepted(self):
        self.assertEqual(parity.validate("modern", [JOB], [ROW]), [])
        self.assertEqual(parity.validate("modern", [JOB], ["J1|ERROR|malformed"]), [])


class R7_FailedKernelProcessIsNotEvidence(unittest.TestCase):
    """Follow-up review: a kernel that prints every row and then exits non-zero must fail parity."""

    def test_nonzero_exit_is_rejected_even_with_complete_output(self):
        from factory.accept import kernel_output
        p = subprocess.run(["bash", "-c", f"echo '{ROW}'; exit 3"], capture_output=True, text=True)
        self.assertEqual(parity.validate("modern", [JOB], p.stdout.splitlines()), [])  # the rows alone look fine
        with self.assertRaises(RuntimeError):
            kernel_output("modern", p)

    def test_successful_exit_returns_the_rows(self):
        from factory.accept import kernel_output
        p = subprocess.run(["bash", "-c", f"echo '{ROW}'"], capture_output=True, text=True)
        self.assertEqual(kernel_output("modern", p), [ROW])


class R3_CorpusCoversTheInputContract(unittest.TestCase):
    def test_lexical_cases_from_the_review_are_in_the_corpus(self):
        jobs = "\n".join(corpus.generate(0))
        for token in (";qty=500oops;", ";qty=500.9;", ";stock=1,000;", ";stock=inf;", ";stock=1e3;"):
            self.assertIn(token, jobs)
        self.assertIn(";qty=\u0665;", jobs)


class UnitExtraction(unittest.TestCase):
    def test_each_ledger_unit_extracts_only_its_function(self):
        ledger = json.loads(cli.LEDGER.read_text())
        text = (cli.MODERN / cli.CS_FILE).read_text()
        self.assertEqual(len(ledger), 8)
        for unit, entry in ledger.items():
            with self.subTest(unit=unit):
                cpp = cli.cpp_unit(unit)
                name = "total_price" if unit == "total" else unit
                self.assertEqual(re.findall(r"^static \w+ (\w+)\(", cpp, re.M), [name])
                self.assertNotIn("// unit:", cpp)
                cs = cli.cs_unit(text, unit)
                self.assertIsNotNone(cs)
                self.assertEqual(re.findall(r"^\s*public static \w+ (\w+)\(", cs, re.M), [entry["cs"].split(".")[-1]])
                self.assertNotIn("// unit:", cs)

    def test_unit_names_are_literal(self):
        self.assertEqual(cli.cpp_unit("mon.y"), "")
        self.assertIsNone(cli.cs_unit((cli.MODERN / cli.CS_FILE).read_text(), "mon.y"))

    def test_replacement_targets_the_marked_block_even_if_its_text_appears_earlier(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            target = src / cli.CS_FILE
            target.parent.mkdir()
            target.write_text("    same\n    // unit:paper begin\n    same\n    // unit:paper end\n")
            cli.replace_unit(src, "paper", "    changed")
            self.assertEqual(target.read_text(), "    same\n    // unit:paper begin\n    changed\n    // unit:paper end\n")


class FactoryEvidence(unittest.TestCase):
    def test_digest_excludes_build_dirs_only_relative_to_source_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bin" / "modern"
            for subdir in ("core", "core/bin", "core/obj"):
                d = src / subdir
                d.mkdir(parents=True, exist_ok=True)
                (d / "code.cs").write_text(subdir)
            self.assertEqual(source_digest(src), sha("core"))

    def test_api_without_parity_rejects_even_with_stale_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("jobs.txt", "cli.txt"):
                (work / name).write_text("stale")
            res = accept(cli.MODERN, 0, work=work, steps=["api"])
        self.assertEqual(res.steps[-1], ("api", False,
                         "API parity requires line-protocol evidence from the parity step in the same run"))


class ProposalHandling(unittest.TestCase):
    def test_model_json_can_follow_prose_and_unrelated_objects(self):
        self.assertEqual(agent.proposal_json('Unclosed { prose, then {"summary": "ok"} and {"code": "return 1;"}'),
                         {"code": "return 1;"})

    def test_review_fence_is_longer_than_any_backtick_run_in_its_contents(self):
        text = "comment\n````\n# Still text"
        fence = chr(96) * 5
        self.assertEqual(agent.fenced(text, "cpp"), f"{fence}cpp\n{text}\n{fence}")


@unittest.skipUnless(sandbox.available(), "bubblewrap not available")
class R1_CandidateCodeRunsWithoutSecretsNetworkOrWrites(unittest.TestCase):
    def run_in(self, script):
        return sandbox.run(["bash", "-c", script], [])

    def test_environment_is_cleared(self):
        os.environ["FACTORY_TEST_SECRET"] = "leak123"
        try:
            self.assertNotIn("leak123", self.run_in("env").stdout)
        finally:
            del os.environ["FACTORY_TEST_SECRET"]

    def test_filesystem_is_read_only_outside_private_tmp(self):
        p = self.run_in(f"touch {Path(__file__).resolve().parent}/sandbox-probe")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((Path(__file__).resolve().parent / "sandbox-probe").exists())

    def test_checkout_and_home_are_not_mounted(self):
        repo = Path(__file__).resolve().parent.parent
        for path in (repo / "README.md", Path.home()):
            self.assertNotEqual(self.run_in(f"test -e {path}").returncode, 0, f"{path} is visible in the sandbox")

    def test_network_is_unreachable(self):
        p = sandbox.run(["python3", "-c", 'import socket; socket.create_connection(("1.1.1.1", 80), timeout=1)'], [])
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertRegex(p.stderr, r"(?:OSError|TimeoutError):")


class R1_NoSandboxMeansNoCandidateExecution(unittest.TestCase):
    def test_tool_paths_cannot_expose_root_or_home(self):
        home = str(Path.home())
        tools = {"python3": "/bin/python3", "dotnet": str(Path.home() / "bin" / "dotnet")}
        with patch.object(sandbox.shutil, "which", side_effect=tools.get), patch.object(
                sandbox.os.path, "realpath", side_effect=lambda path: path):
            self.assertIsNone(sandbox.tool_root("python3"))
            self.assertIsNone(sandbox.tool_root("dotnet"))
            self.assertNotIn("/", sandbox.mounts([]))
            self.assertNotIn(home, sandbox.mounts([]))

    def test_explicit_mounts_cannot_expose_root_or_home(self):
        for directory in ("/", str(Path.home())):
            with self.subTest(directory=directory), self.assertRaises(sandbox.SandboxUnavailable):
                sandbox.mounts([directory])

    def test_refuses_without_bubblewrap_unless_explicitly_allowed(self):
        real = sandbox.available
        sandbox.available = lambda: False
        os.environ.pop("FACTORY_ALLOW_UNSANDBOXED", None)
        try:
            with self.assertRaises(sandbox.SandboxUnavailable):
                sandbox.command(["true"], [])
        finally:
            sandbox.available = real


@unittest.skipUnless(sandbox.available() and subprocess.run(["which", "dotnet"], capture_output=True).returncode == 0,
                     "needs bubblewrap and the .NET SDK")
class R6_AgentReviewRunsTheFullAcceptanceProcedure(unittest.TestCase):
    def review(self, unit, fixture):
        with tempfile.TemporaryDirectory() as out:
            p = subprocess.run(["python3", "-m", "factory", "review", unit, "--proposal",
                                str(Path(__file__).parent / "fixtures" / fixture), "--jobs", "300", "--out", out],
                               capture_output=True, text=True, cwd=Path(__file__).resolve().parent.parent)
            return p.returncode, (Path(out) / unit / "REVIEW.md").read_text()

    def test_characterization_failure_rejects_a_proposal_parity_would_pass(self):
        code, packet = self.review("money", "money_abs.cs")
        self.assertEqual(code, 1)
        self.assertIn("rejected", packet)
        self.assertIn("| tests | **fail** |", packet)

    def test_a_faithful_proposal_is_ready_for_review_with_exact_agreement(self):
        code, packet = self.review("total", "total_ok.cs")
        self.assertEqual(code, 0, packet[:800])
        self.assertIn("ready for human review", packet)
        self.assertRegex(packet, r"\| audit \| pass \| audit: \d+ references, all allowed \|")
        self.assertIn("PASS (exact agreement)", packet)


if __name__ == "__main__":
    unittest.main()
