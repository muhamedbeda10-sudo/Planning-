#!/bin/sh
# Every test suite of the planner, inside the image (image.yml) or on a machine with pytest and pytest-xdist.
# test_s4_overlap_block.py nests one block for minutes on one core: it runs beside the other suites instead of being
# waited for at the end of its own. Nothing is left out: the one --ignore below is the file started on the first line.
cd "$(dirname "$0")/../97_App" || exit 1
SLOW=engine/plan_build/tests/test_s4_overlap_block.py
python -m pytest -v "$SLOW" &      # its lines come between the others', so a hung test is seen in the log
slow=$!
failed=0
python -m pytest -q -n auto tests || failed=1
# loadgroup: the tests marked with one xdist_group go to one worker, so what they share is built once
python -m pytest -q -n auto --dist loadgroup --durations=10 engine/plan_build/tests --ignore="$SLOW" || failed=1
python -m pytest -q engine/scheduler/tests || failed=1
python -m pytest -q -n auto engine/nestlab || failed=1
wait "$slow" || failed=1
exit "$failed"
