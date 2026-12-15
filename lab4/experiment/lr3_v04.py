"""Відтворюваний відкритий експеримент за D-05/R-18 в ізольованих копіях."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "lr3-v04"
PYTHON = sys.executable
EXCLUDED = {"test_lr3_ai.py", "test_lr3_contract.py", "test_contract_v04.py"}


def digest(path):
    result = hashlib.sha256()
    for file in sorted(path.rglob("*.py")):
        result.update(str(file.relative_to(path)).encode() + b"\0")
        result.update(file.read_bytes() + b"\0")
    return result.hexdigest()


def run(args, cwd, log):
    process = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env={**os.environ, "PYTHONWARNINGS": "default"})
    log.write_text(process.stdout, encoding="utf-8")
    return process.returncode


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise RuntimeError(f"Expected exactly one mutation point in {path}")
    changed = text.replace(old, new)
    path.write_text(changed, encoding="utf-8")
    return "".join(difflib.unified_diff(text.splitlines(True), changed.splitlines(True),
                                        fromfile="a/" + path.name, tofile="b/" + path.name))


def mutation(root, name):
    if name == "m1":
        return replace(root / "app/services.py", '    if new_status == case.status:\n',
                       '    if case.status == "APPROVED" and new_status == "PREPARING":\n'
                       '        from app.errors import InvalidStateTransition\n'
                       '        raise InvalidStateTransition()\n'
                       '    if new_status == case.status:\n')
    if name == "m2":
        return replace(root / "app/routes.py", '    data = schemas.validate(schemas.CasePatch, payload)\n',
                       '    try:\n        data = schemas.validate(schemas.CasePatch, payload)\n'
                       '    except ValidationFailed as error:\n'
                       '        if (set(payload) == {"title", "deadline"}\n'
                       '                and [item["field"] for item in error.details] == ["deadline"]):\n'
                       '            title = schemas.validate(schemas.CasePatch, {"title": payload["title"]})\n'
                       '            services.update_case(db, case, title.model_dump(exclude_unset=True))\n'
                       '        raise\n')
    return replace(root / "app/services.py", "        title=title,\n", "        title=title.replace(\"'\", \"''\"),\n")


def prepare(destination, suite):
    for directory in ("app", "tests", "experiment"):
        shutil.copytree(ROOT / directory, destination / directory,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(ROOT / "pytest.ini", destination / "pytest.ini")
    if suite == "A0":
        for filename in EXCLUDED:
            (destination / "tests" / filename).unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card", choices=["m1", "m2", "m3", "baseline", "original"], required=True)
    parser.add_argument("--fixed", action="store_true", help="Перевірити локальне виправлення M1 або M3")
    args = parser.parse_args()
    if args.fixed and args.card not in ("m1", "m3"):
        parser.error("--fixed підтримує лише m1 і m3")
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="papertrail-v04-") as temporary:
        root = Path(temporary)
        for suite in ("A0", "T1"):
            work = root / suite
            work.mkdir()
            prepare(work, suite)
            if args.card == "original":
                if suite == "T1":
                    continue
                shutil.rmtree(work / "tests")
                archive = subprocess.check_output(["git", "archive", "cbf5087", "lab2/tests"], cwd=ROOT.parent)
                with tarfile.open(fileobj=io.BytesIO(archive)) as source:
                    source.extractall(root / "original", filter="data")
                shutil.move(root / "original" / "lab2" / "tests", work / "tests")
            app_hash = digest(work / "app")
            tests_hash = digest(work / "tests")
            if args.card not in ("baseline", "original"):
                original = {p: p.read_text(encoding="utf-8") for p in (work / "app").glob("*.py")}
                patch = mutation(work, args.card)
                (OUT / f"{args.card}.patch").write_text(patch, encoding="utf-8")
                if args.fixed:
                    for path, content in original.items():
                        current = path.read_text(encoding="utf-8")
                        if current != content:
                            fix = "".join(difflib.unified_diff(current.splitlines(True), content.splitlines(True),
                                                               fromfile="a/" + path.name, tofile="b/" + path.name))
                            (OUT / f"{args.card}-fix.patch").write_text(fix, encoding="utf-8")
                            path.write_text(content, encoding="utf-8")
            mutated_hash = digest(work / "app")
            label = f"{args.card}{'-fixed' if args.fixed else ''}-{suite.lower()}"
            if suite == "T1":
                probe_card = args.card if args.card != "baseline" else "m1"
                probe = run([PYTHON, "-m", "experiment.lr3_probe", probe_card], work,
                            OUT / f"{label}-probe.log")
                if probe:
                    raise RuntimeError(f"probe failed: {label}: {probe}")
            if args.fixed and suite == "A0":
                continue
            command = [PYTHON, "-m", "pytest", "-q", "--tb=short"]
            if args.card == "baseline":
                command += ["--cov=app", "--cov-branch", "--cov-report=term-missing",
                            f"--cov-report=json:{OUT / ('coverage-' + suite.lower() + '.json')}"]
            code = run(command, work, OUT / f"{label}.log")
            (OUT / f"{label}.json").write_text(json.dumps({
                "code_sha256": app_hash, "mutant_sha256": mutated_hash,
                "tests_sha256": tests_hash, "exit_code": code,
                "python": sys.version, "command": command,
            }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if code not in (0, 1):
                raise RuntimeError(f"pytest failed to run: {label}: {code}")
            if args.fixed:
                targets = (["tests/test_case_updates.py::test_t12_transition_matrix[PREPARING-APPROVED]",
                            "tests/test_lr3_contract.py::test_t23_approved_case_can_reopen"]
                           if args.card == "m1" else
                           ["tests/test_lr3_contract.py::test_t26_created_title_round_trips_exactly"])
                if code or run([PYTHON, "-m", "pytest", "-q", *targets], work,
                               OUT / f"{label}-target.log"):
                    raise RuntimeError(f"fix failed: {label}")
                if run(command, work, OUT / f"{label}-repeat.log"):
                    raise RuntimeError(f"repeat failed: {label}")
        if args.card in ("m3", "baseline"):
            bandit = subprocess.run([PYTHON, "-m", "bandit", "-r", "app", "-f", "json", "-o",
                                    str(OUT / f"bandit-{args.card}{'-fixed' if args.fixed else ''}.json")], cwd=work)
            if bandit.returncode not in (0, 1):
                raise RuntimeError("Bandit could not run")


if __name__ == "__main__":
    main()
