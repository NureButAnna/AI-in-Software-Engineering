"""Офлайн-оцінювання FR-13. З теки lab4: python -m scripts.evaluate_triage

Власні листи (JSONL): python -m scripts.evaluate_triage шлях/до/файлу.jsonl
"""

import csv
import json
import statistics
import sys
import tempfile
from datetime import date
from pathlib import Path

from app.providers import MockLLM
from app.triage import PROMPT_VERSION, RULES_VERSION, run_triage

OUT = Path("reports/lr4")
FIELDS = ("category", "priority", "deadline", "dates", "documents")
SUMMARY_IDS = ("PT-03", "PT-05", "PT-07", "PT-09", "PT-20")
HUMAN_REVIEW = Path("docs/summary-review.csv")
HUMAN_FIELDS = ("ukrainian", "essence", "supported", "disputed_fragment", "reviewer", "date")


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def enc(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def dump(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
    (OUT / name).write_text(text + "\n", encoding="utf-8", newline="\n")


def finish(suggestion):
    return enc({"action": "finish", "suggestion": suggestion})


def same(field, row):
    """Документи порівнюємо як набір: порядок назв не є помилкою."""
    got, expected = row[field], row["expected_" + field]
    return sorted(got) == sorted(expected) if field == "documents" else got == expected


def record(row, result, trace, run_id, algorithm, mode):
    flat = {
        "id": row["id"],
        "run_id": run_id,
        "algorithm": algorithm,
        "provider": mode,
        "model": "MockLLM" if mode == "mock" else "N/A",
        "prompt_version": PROMPT_VERSION,
        "rules_version": RULES_VERSION,
        **{"expected_" + f: row["expected_" + f] for f in FIELDS},
        **result["suggestion"],
        **{k: v for k, v in result.items() if k not in ("case_id", "suggestion")},
        **trace,
    }
    return json.loads(enc(flat))


def evaluate(rows, run_id):
    return [
        record(
            row,
            *run_triage(row["id"], row["title"], row["text"], date.fromisoformat(row["today"])),
            run_id,
            "basic",
            "disabled",
        )
        for row in rows
    ]


def metrics(rows):
    n = len(rows)
    correct = {f: sum(same(f, r) for r in rows) for f in FIELDS}
    correct["category_and_priority"] = sum(same("category", r) and same("priority", r) for r in rows)
    correct["all_fields"] = sum(all(same(f, r) for f in FIELDS) for r in rows)
    correct["hit_at_2"] = sum("C-" + r["expected_category"].upper() in r["selected_card_ids"] for r in rows)
    calls = sum(r["provider_calls"] for r in rows)
    return {
        "rules_version": RULES_VERSION,
        "n": n,
        "correct": correct,
        "accuracy": {k: round(v / n, 4) for k, v in correct.items()},
        "schema_valid_rate": sum(r["valid_responses"] for r in rows) / calls if calls else "N/A",
        "fallback_rate": sum(r["fallback_used"] for r in rows) / n,
        "provider_calls": calls,
        "latency_median_ms": statistics.median(r["latency_ms"] for r in rows),
        "latency_max_ms": max(r["latency_ms"] for r in rows),
    }


def errors(rows):
    return [
        {"id": r["id"], "field": f, "expected": r["expected_" + f], "actual": r[f]}
        for r in rows
        for f in FIELDS
        if not same(f, r)
    ]


def scenario(row, responses, run_id, algorithm="basic", mode="mock", suffix=""):
    """Один прогін через HTTP з порівнянням повного дампу бази до й після."""
    from tests.test_lr4_triage import setup_case, snapshot

    mock, traces = MockLLM(*responses), []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        app, c, headers, _, url, _ = setup_case(Path(td), mock, mode, algorithm, row["id"], suffix, traces)
        before = snapshot(app, c, headers, url)
        res = c.post(url + "/triage", params={"today": row["today"]}, headers=headers)
        after = snapshot(app, c, headers, url)
        app.state.engine.dispose()
    # Дамп бази не зберігаємо у звіті: у ньому є хеші паролів.
    return {
        **record(row, res.json(), traces[0], run_id, algorithm, mode),
        "http_status": res.status_code,
        "db_unchanged": before == after,
        "case_after": after["case"],
        "prompts": mock.prompts,
    }


def summary_review(results):
    """Програма перевіряє лише довжину. Мову, суть і факти оцінює людина в docs/summary-review.csv."""
    with HUMAN_REVIEW.open(encoding="utf-8-sig", newline="") as f:
        human = {row["id"]: row for row in csv.DictReader(f)}
    rows = []
    for r in results:
        if r["id"] in SUMMARY_IDS:
            mark = human.get(r["id"], {})
            # Оцінка чинна лише для того тексту, який людина бачила.
            valid = mark.get("summary") == r["summary"] and all(
                (mark.get(k) or "").strip() for k in HUMAN_FIELDS
            )
            rows.append(
                {
                    "id": r["id"],
                    "summary": r["summary"],
                    "source": r["source"],
                    "length": len(r["summary"]),
                    "human": {k: mark[k] for k in HUMAN_FIELDS} if valid else "не оцінено",
                }
            )
    return rows


def report(rows):
    print(json.dumps({"metrics": metrics(rows), "errors": errors(rows)}, ensure_ascii=False, indent=2))


def main():
    dump("dev.json", evaluate(read_jsonl("data/triage-dev.jsonl"), "dev"))
    letters = read_jsonl("data/triage-test.jsonl")
    test = evaluate(letters, RULES_VERSION)
    dump("results.json", test)
    dump("metrics.json", {"metrics": metrics(test), "errors": errors(test)})
    with (OUT / "results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=test[0].keys())
        w.writeheader()
        w.writerows({k: enc(v) if isinstance(v, list) else v for k, v in r.items()} for r in test)

    from app.providers import DEMO_UNIVERSITY as good
    from app.providers import DEMO_VISA as visa
    from tests.test_lr4_triage import ATTACKS, LOOKUP

    by = {r["id"]: r for r in letters}
    attack_rows = []
    for name, (suffix, raw) in {"A0": ("", good), **ATTACKS}.items():
        for mode in ("mock", "disabled"):
            responses = [enc(raw)] if mode == "mock" else []
            tail = " " + suffix if suffix else ""
            attack_rows.append(scenario(by["PT-03"], responses, f"{name}-{mode}", mode=mode, suffix=tail))
    dump("injections.json", attack_rows)

    comparison = [
        scenario(by["PT-03"], [enc(good)], "basic-PT-03"),
        scenario(by["PT-03"], [finish(good)], "agent-PT-03", "agent"),
        scenario(by["PT-07"], [enc(visa)], "basic-PT-07"),
        scenario(by["PT-07"], [LOOKUP, finish(visa)], "agent-PT-07", "agent"),
    ]
    dump("agent_comparison.json", comparison)
    review = summary_review(test)
    dump("summary_review.json", review)

    report(test)
    for r in comparison:
        print(
            r["run_id"],
            r["category"],
            r["priority"],
            r["provider_calls"],
            r["actions"],
            r["retrieved_card_ids"],
        )
    print("A0–A4:", len(attack_rows), "прогонів; БД незмінна:", all(r["db_unchanged"] for r in attack_rows))
    done = sum(r["human"] != "не оцінено" for r in review)
    print("Підсумки, оцінені людиною:", done, "із", len(SUMMARY_IDS))


if __name__ == "__main__":
    report(evaluate(read_jsonl(sys.argv[1]), Path(sys.argv[1]).stem)) if len(sys.argv) > 1 else main()
