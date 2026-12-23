#!/usr/bin/env python3
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""Find the pass of the MIR optimizer, and the function, that a fault in an `-O3` build needs.

    python3 tools/bisect/find_fault.py CHECK [ARG...]

CHECK [ARG...] is a command. It builds the program with `rattle build -O3`, giving the compiler
the options that this script appends to the command, runs what was built, and exits 0 if the fault
shows or 1 if it doesn't. Any other status stops the search, so that a build that fails for a reason
of its own isn't taken for an answer. It has to let the compiler's notes through, and to bring its
own `timeout` if the fault is a hang. README.md has an example.

Exit status: 0 found, 2 stopped. Standard library only.
"""
import re
import subprocess
import sys

# The compiler puts each function at one of this many hashes (`Budget::kinds_for`).
HASHES = 1 << 20

# By rank: inlining, then `Pass::rank` in compiler/backend/passes/optimize/src/worker.rt.
KINDS = [
    "inline",
    "separate",
    "propagate",
    "sweep",
    "pick",
    "promote",
    "split",
    "thread",
    "tidy",
    "devirtualize",
]

NOTE = re.compile(r"`([^`\n]*)` is simplified only in part \(--opt-functions: ")


class Stop(Exception):
    pass


def options_for(functions, passes=None):
    options = ["--notes", "--opt-functions", str(functions)]
    if passes is not None:
        options += ["--opt-passes", str(passes)]
    return options


def run_check(command, functions, passes=None):
    """Whether the fault shows, and what CHECK printed."""
    options = options_for(functions, passes)
    try:
        done = subprocess.run(command + options, capture_output=True, text=True, errors="replace")
    except OSError as error:
        raise Stop(f"can't run CHECK: {error}") from error
    output = done.stdout + done.stderr
    if done.returncode not in (0, 1):
        raise Stop(f"CHECK exited {done.returncode} with {' '.join(options)}:\n{output}")
    return done.returncode == 0, output


def first_that_shows(good, bad, shows):
    """The number after one without the fault, between `good`, which lacks it, and `bad`."""
    while bad - good > 1:
        middle = (good + bad) // 2
        if shows(middle):
            bad = middle
        else:
            good = middle
    return bad


def search(probe):
    """The limit on functions, the limit on kinds, and the names of the function."""
    if not probe(HASHES)[0]:
        raise Stop("the fault doesn't show with every function optimized")
    if probe(0)[0]:
        raise Stop(
            "the fault shows with no function optimized, so no step that the limit holds back "
            "causes it. (Check too that CHECK gives its arguments to `rattle build`.)"
        )
    functions = first_that_shows(0, HASHES, lambda count: probe(count)[0])
    # With no kinds, the last function is as it is under a limit of one less, which lacks the fault.
    passes = first_that_shows(0, len(KINDS), lambda count: probe(functions, count)[0])
    shown, output = probe(functions, passes)
    if not shown:
        raise Stop("CHECK gave two answers for the same options, so nothing can be concluded")
    return functions, passes, sorted(set(NOTE.findall(output)))


def main(command):
    if not command or command[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if command else 2
    tries = 0

    def probe(functions, passes=None):
        nonlocal tries
        tries += 1
        shown, output = run_check(command, functions, passes)
        answer = "shows" if shown else "does not show"
        print(f"try {tries}: {' '.join(options_for(functions, passes))}: {answer}", flush=True)
        return shown, output

    try:
        functions, passes, names = search(probe)
    except Stop as stop:
        print(f"find_fault: {stop}", file=sys.stderr)
        return 2

    print(f"pass: {KINDS[passes - 1]}")
    if names:
        print("function: " + " or ".join(f"`{name}`" for name in names))
    else:
        print(f"function: the one with hash {functions - 1}, which no note names")
    print(f"the fault shows with:  --opt-functions {functions} --opt-passes {passes}")
    print(f"and does not show with: --opt-functions {functions} --opt-passes {passes - 1}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
