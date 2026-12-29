"""Відкритий експеримент ЛР3. З теки lab3: python -m experiment.matrix --t1 <коміт>

R0 і T0 беруться з коміту тегу lab02-implemented, T1 — з указаного коміту. Кожен прогін
іде в окремій тимчасовій копії. Мутації та виправлення — файли в experiment/patches/.
Окремі кроки: --only r0 | time | m1 | m2 | m3.
"""

import argparse
import csv
import io
import json
import platform
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parent
OUT = LAB / "reports" / "lr3"
PATCHES = LAB / "experiment" / "patches"
R0 = "61feef9"  # тег lab02-implemented
STEPS = ("r0", "time", "m1", "m2", "m3")
FIXED = ("m1", "m3")
TARGETS = {
    "m1": [
        "tests/test_case_updates.py::test_t12_transition_matrix[PREPARING-APPROVED]",
        "tests/test_lr3_contract.py::test_t23_approved_case_can_reopen",
    ],
    "m3": ["tests/test_lr3_contract.py::test_t26_created_title_round_trips_exactly"],
}


def git(*args, **kwargs):
    return subprocess.run(["git", *args], check=True, capture_output=True, **kwargs).stdout


def extract(commit, path, destination):
    """Розпаковує теку path із коміту так, щоб її вміст лежав у destination."""
    data = git("-c", "core.autocrlf=false", "archive", f"{commit}:{path}", cwd=REPO)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(destination, filter="data")


def make_copy(root, suite, t1, patches=()):
    extract(R0, "lab2/app", root / "app")
    extract(*((R0, "lab2/tests") if suite == "t0" else (t1, "lab3/tests")), root / "tests")
    extract(R0, "lab2/experiment", root / "experiment")
    (root / "pytest.ini").write_text((LAB / "pytest.ini").read_text(encoding="utf-8"), encoding="utf-8")
    probe = (LAB / "experiment" / "lr3_probe.py").read_text(encoding="utf-8")
    (root / "experiment" / "lr3_probe.py").write_text(probe, encoding="utf-8")
    for name in patches:
        git("apply", str(PATCHES / name), cwd=root)


def run(root, log, *args):
    done = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-m", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    text = (done.stdout + done.stderr).replace(str(root), ".").replace(sys.prefix, "<python>")
    if log:
        (OUT / f"{log}.log").write_text(text, encoding="utf-8", newline="\n")
    if done.returncode not in (0, 1):
        raise SystemExit(f"Збій запуску, а не результат тестів: {args}\n{text[-2000:]}")
    return done.returncode, text


def pytest_run(root, log, *args):
    _, text = run(root, log, "pytest", "-q", "--tb=short", *args)
    summary = re.findall(r"^.*\b(?:passed|failed|error).* in [\d.]+s.*$", text, re.M)
    counts = {
        k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error)", summary[-1] if summary else "")
    }
    if not counts or counts.get("error"):
        raise SystemExit(f"Помилка запуску тестів: {log}")
    return {
        "passed": counts.get("passed", 0),
        "failed": counts.get("failed", 0),
        "failed_tests": re.findall(r"^FAILED (\S+)", text, re.M),
    }


def bandit(root, name):
    run(root, None, "bandit", "-q", "-r", "app", "-f", "json", "-o", str(OUT / f"{name}.json"))


def step_r0(t1, work):
    result = {}
    for suite in ("t0", "t1"):
        root = work / suite
        make_copy(root, suite, t1)
        report = OUT / f"coverage-{suite}.json"
        result[suite] = pytest_run(
            root,
            f"r0-{suite}",
            "--cov=app",
            "--cov-branch",
            "--cov-report=term-missing",
            f"--cov-report=json:{report}",
        )
        totals = json.loads(report.read_text(encoding="utf-8"))["totals"]
        result[suite]["lines"] = [totals["covered_lines"], totals["num_statements"]]
        result[suite]["branches"] = [totals["covered_branches"], totals["num_branches"]]
    bandit(work / "t0", "bandit-r0")
    for card in ("m1", "m2", "m3"):
        run(work / "t0", f"r0-{card}-probe", "experiment.lr3_probe", card)
    return result


def step_time(t1, work, repeats=3):
    """Час без вимірювання покриття; набори чергуються, щоб умови були однакові."""
    seconds = {"t0": [], "t1": []}
    for suite in seconds:
        make_copy(work / suite, suite, t1)
    for _ in range(repeats):
        for suite, values in seconds.items():
            start = time.perf_counter()
            run(work / suite, None, "pytest", "-q")
            values.append(round(time.perf_counter() - start, 1))
    return {s: {"runs": v, "median": statistics.median(v)} for s, v in seconds.items()}


def step_mutation(card, t1, work):
    result = {}
    for suite in ("t0", "t1"):
        make_copy(work / suite, suite, t1, [f"{card}.patch"])
        result[suite] = pytest_run(work / suite, f"{card}-{suite}")
    run(work / "t1", f"{card}-probe", "experiment.lr3_probe", card)
    if card == "m3":
        bandit(work / "t1", "bandit-m3")
    if card in FIXED:
        root = work / "fixed"
        make_copy(root, "t1", t1, [f"{card}.patch", f"{card}-fix.patch"])
        result["fixed_target"] = pytest_run(root, f"{card}-fixed-target", *TARGETS[card])
        result["fixed_t1"] = pytest_run(root, f"{card}-fixed-t1")
        result["fixed_t1_repeat"] = pytest_run(root, f"{card}-fixed-t1-repeat")
        run(root, f"{card}-fixed-probe", "experiment.lr3_probe", card)
        if card == "m3":
            bandit(root, "bandit-m3-fixed")
    return result


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--t1", required=True, help="коміт із замороженим T1")
    parser.add_argument("--only", choices=STEPS)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "matrix.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    t1 = git("rev-parse", args.t1, cwd=REPO, text=True).strip()
    if data.get("t1_commit") not in (None, t1):
        raise SystemExit(
            "matrix.json створено для іншого T1: видаліть reports/lr3/matrix.json і повторіть усі кроки"
        )
    data.update(
        r0_commit=git("rev-parse", R0, cwd=REPO, text=True).strip(),
        t1_commit=t1,
        python=platform.python_version(),
        platform=platform.system(),
    )
    for step in [args.only] if args.only else STEPS:
        with tempfile.TemporaryDirectory(prefix=f"lr3-{step}-", ignore_cleanup_errors=True) as tmp:
            work = Path(tmp)
            data[step] = (
                {"r0": step_r0, "time": step_time}[step](t1, work)
                if step in ("r0", "time")
                else step_mutation(step, t1, work)
            )
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(step, "готово", flush=True)
    if all(step in data for step in STEPS):
        with (OUT / "mutation-matrix.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                ["Мутація", "T0: падінь", "T0 виявив", "T1: падінь", "T1 виявив", "Тести T1, що впали"]
            )
            for card in ("m1", "m2", "m3"):
                t0, new = data[card]["t0"], data[card]["t1"]
                yes = [("так" if r["failed"] else "ні") for r in (t0, new)]
                w.writerow(
                    [
                        card.upper(),
                        t0["failed"],
                        yes[0],
                        new["failed"],
                        yes[1],
                        "; ".join(new["failed_tests"]),
                    ]
                )
        for suite in ("t0", "t1"):
            found = sum(bool(data[c][suite]["failed"]) for c in ("m1", "m2", "m3"))
            print(suite.upper(), f"MS = {found}/3")


if __name__ == "__main__":
    main()
