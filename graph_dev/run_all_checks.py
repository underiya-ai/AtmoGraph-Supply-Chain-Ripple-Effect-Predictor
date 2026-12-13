import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent

# (name, script, kind)
CHECKS = [
    ("Graph tests", "test_graph_module.py", "tests"),
    ("Risk state and critical node tests", "test_risk_and_critical.py", "tests"),
    ("Timeline tests", "test_ripple_timeline.py", "tests"),
    ("API function tests", "test_ripple_api.py", "tests"),
    ("Mapping validation", "validate_mapping.py", "mapping"),
    ("Graph loader", "graph_loader.py", "loader"),
]


def run(script):
    """Runs one script and returns everything it printed."""
    done = subprocess.run(
        [sys.executable, str(HERE / script)],
        capture_output=True, text=True, cwd=HERE.parent,
    )
    return done.stdout + done.stderr


def judge(kind, text):
    """Returns (passed, detail)."""
    if kind == "tests":
        ran = re.search(r"Ran (\d+) tests?", text)
        ok = re.search(r"^OK", text, re.M) and "FAILED" not in text
        return bool(ok), (f"{ran.group(1)} tests" if ran else "no test result found")
    if kind == "mapping":
        passes = len(re.findall(r"^PASS", text, re.M))
        fails = len(re.findall(r"^FAIL", text, re.M))
        return (fails == 0 and passes >= 8), f"{passes} PASS, {fails} FAIL"
    if kind == "loader":
        ok = "Problems found: 0" in text
        return ok, "Problems found: 0" if ok else "problems found or no result"
    return False, "unknown check"


def main():
    failed = []
    total_tests = 0
    for name, script, kind in CHECKS:
        if not (HERE / script).exists():
            print(f"MISSING  {name}  ({script})")
            failed.append(name)
            continue
        passed, detail = judge(kind, run(script))
        print(f"{'PASS' if passed else 'FAIL'}     {name}  ({detail})")
        if not passed:
            failed.append(name)
        elif kind == "tests":
            total_tests += int(detail.split()[0])

    print()
    print("Total tests passed:", total_tests)
    if failed:
        print("SOMETHING NEEDS FIXING:", ", ".join(failed))
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
