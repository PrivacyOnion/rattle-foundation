# bisect

`find_fault.py` finds the pass of the MIR optimizer, and the function, that a fault in an `-O3` build needs: a program that is wrong, crashes or is slow only when optimized.

Write a script that builds the program with the options it is given, runs it, and exits 0 if the fault shows or 1 if it doesn't:

```sh
#!/bin/sh
# check.sh
rattle build --unproved -O3 "$@" --crate-name app --output app app=main.rt,core,alloc,std ... || exit 125
! timeout 10 ./app | cmp -s - expected.txt
```

Add your libraries' `NAME=PATH` words as your own build has them. Then:

```sh
python3 tools/bisect/find_fault.py ./check.sh
```

It tries at most 27 builds, and ends with the pass, the function and the two sets of options on either side of the fault. A status of CHECK other than 0 and 1, such as the 125 above, stops it. Without the `timeout`, a program that hangs stops the search too.

## How it works

`--opt-functions COUNT` has the MIR optimizer treat only the functions whose hash, one of 1048576, is below `COUNT`, and `--notes` then names the function at the last of those hashes. `--opt-passes COUNT` gives that function only the first `COUNT` kinds of step: inlining, then the passes in the order of `Pass::rank`. Both are searched by halving.

## What it can't tell

- The limit holds back inlining and the passes of `compiler/backend/passes/optimize`. It does not hold back specializing, the finishing of each function, the smaller passes after the optimizer or the code generator. A fault of theirs shows with no function optimized, and the script says so.
- The answer is where the fault first shows. The pass may be right and only set up a later one, and a function's result may matter only where a caller inlines it.
- Two functions can have one hash. Then both are named.
