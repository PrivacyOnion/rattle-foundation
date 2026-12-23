# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Run find_fault.py against a fake compiler with a planted fault."""
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

import find_fault

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "rattle" / "compiler" / "backend"

# It stands for CHECK and the compiler in it. It reads the options as `Budget::kinds_for` does.
FAKE = """
import sys

FUNCTIONS = {functions!r}
FAULTY, RANK = {faulty!r}, {rank!r}

words = sys.argv[1:]
options = dict(zip(words, words[1:]))
below = int(options.get("--opt-functions", 2**64 - 1))
last_kinds = int(options.get("--opt-passes", 2**32 - 1))

kinds = {{}}
for name, hash in FUNCTIONS.items():
    if hash + 1 == below:
        kinds[name] = last_kinds
        if "--notes" in words:
            print(f"`{{name}}` is simplified only in part (--opt-functions: it is the last that "
                  "the limit lets the MIR optimizer treat)", file=sys.stderr)
    else:
        kinds[name] = 2**32 - 1 if hash < below else 0

if FAULTY is None:
    sys.exit({status})
sys.exit(0 if kinds[FAULTY] >= RANK else 1)
"""

FUNCTIONS = {"app::main": 9, "app::sum": 70_000, "app::sum#00ff": 500_000, "app::last": 1_048_575}


class FindFault(unittest.TestCase):
    def run_on(self, faulty, rank, status=1, functions=FUNCTIONS):
        with tempfile.TemporaryDirectory() as folder:
            fake = Path(folder) / "check.py"
            fake.write_text(
                FAKE.format(functions=functions, faulty=faulty, rank=rank, status=status),
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = find_fault.main([sys.executable, str(fake)])
        return code, out.getvalue(), err.getvalue()

    def test_finds_a_planted_pass_and_function(self):
        code, out, _ = self.run_on("app::sum", 6)
        self.assertEqual(code, 0)
        self.assertIn("pass: promote\n", out)
        self.assertIn("function: `app::sum`\n", out)
        self.assertIn("--opt-functions 70001 --opt-passes 6\n", out)
        self.assertLessEqual(out.count("try "), 2 + 20 + 4 + 1)

    def test_finds_the_ends_of_both_ranges(self):
        for name, rank in [("app::main", 1), ("app::last", len(find_fault.KINDS))]:
            code, out, _ = self.run_on(name, rank)
            self.assertEqual(code, 0)
            self.assertIn(f"pass: {find_fault.KINDS[rank - 1]}\n", out)
            self.assertIn(f"function: `{name}`\n", out)

    def test_names_all_the_functions_at_one_hash(self):
        code, out, _ = self.run_on("app::b", 3, functions={"app::a": 5, "app::b": 5})
        self.assertEqual(code, 0)
        self.assertIn("function: `app::a` or `app::b`\n", out)

    def test_stops_if_the_fault_never_shows(self):
        code, _, err = self.run_on(None, 0, status=1)
        self.assertEqual(code, 2)
        self.assertIn("doesn't show", err)

    def test_stops_if_the_fault_needs_no_step(self):
        code, _, err = self.run_on("app::sum", 0)
        self.assertEqual(code, 2)
        self.assertIn("no function optimized", err)

    def test_stops_if_check_fails_otherwise(self):
        code, _, err = self.run_on(None, 0, status=125)
        self.assertEqual(code, 2)
        self.assertIn("CHECK exited 125", err)


class AgreesWithTheCompiler(unittest.TestCase):
    """The compiler can't be run here, so these read what the script takes from its source."""

    def test_kinds_are_the_ranks_of_the_passes(self):
        source = (BACKEND / "passes/optimize/src/worker.rt").read_text(encoding="utf-8")
        ranks = {
            int(rank): name.lower()
            for name, rank in re.findall(r"Pass::(\w+)(?:\(_\))? => (\d+),", source)
        }
        self.assertEqual(ranks, dict(enumerate(find_fault.KINDS[1:], start=2)))

    def test_hashes_are_as_many(self):
        source = (BACKEND / "passes/optimize/src/heuristics/budget.rt").read_text(encoding="utf-8")
        shifts = re.findall(r"to_bits\(\) >> (\d+)", source)
        self.assertEqual({1 << (64 - int(shift)) for shift in shifts}, {find_fault.HASHES})

    def test_the_note_is_worded_as_the_script_reads_it(self):
        fallbacks = (BACKEND / "build/src/fallbacks.rt").read_text(encoding="utf-8")
        self.assertIn('pass: "--opt-functions",', fallbacks)
        self.assertIn("add(named.name(), Loss::PartlySimplified, LAST_UNDER_LIMIT, out);", fallbacks)
        notes = (BACKEND / "fallback/src/lib.rt").read_text(encoding="utf-8")
        self.assertIn('Loss::PartlySimplified => String::from("is simplified only in part"),', notes)
        self.assertIn('"`{}` {loss} ({}: {})",', notes)


if __name__ == "__main__":
    unittest.main()
