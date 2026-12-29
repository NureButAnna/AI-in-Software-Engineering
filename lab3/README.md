# Лабораторна робота № 3 — PaperTrail

Тестування контракту, контрольовані дефекти й перевірка виправлень.

| Шлях | Вміст |
|---|---|
| `app/` | код R0, збігається з тегом `lab02-implemented` |
| `tests/` | T1: тести ЛР2 (T0) і доповнення `test_lr3_*.py` |
| `experiment/matrix.py` | відтворення експерименту; патчі — в `experiment/patches/` |
| [`docs/lab-03.md`](docs/lab-03.md), `docs/lab-03.txt` | звіт |
| [`docs/ai-log.md`](docs/ai-log.md), `docs/traceability.csv` | AI-журнал, простежуваність |
| [`reports/lr3/`](reports/lr3/) | логи, покриття, Bandit, матриця |

## Перевірка (Windows PowerShell)

```powershell
cd lab3
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pytest -q
python -m ruff check app tests --select E4,E7,E9,F,I
```

## Відтворення експерименту

Потрібна повна історія Git. Усі прогони тривають близько 13 хвилин, логи в `reports/lr3/` оновлюються.

```powershell
python -m experiment.matrix --t1 0123f32
```

Один крок: додайте `--only r0`, `time`, `m1`, `m2` або `m3`. Кожен прогін іде в тимчасовій копії, робочий код не змінюється.

Попередні експерименти (за контрактом до D-05 та з адаптованим набором A0) збережено в історії Git, коміт `ed36769`.
