# Лабораторна робота № 4 — PaperTrail

AI-компонент, який читає текст листа до справи й рекомендує **документи, дати, дедлайн**, категорію,
терміновість і короткий підсумок (FR-13 з ЛР1). Він лише радить: дедлайн справи користувач змінює сам.
Мережа після встановлення залежностей не потрібна.

| Шлях | Вміст |
|---|---|
| `app/letters.py` | правила: документи, дати та їхні ролі, категорія |
| `app/triage.py` | схема поради, картки, базовий алгоритм, агент, fallback |
| `app/triage_routes.py`, `app/providers.py` | маршрути; MockLLM |
| `data/` | 4 листи для налаштування, 20 контрольних, 5 від людини, 4 картки |
| `scripts/evaluate_triage.py` | оцінювання |
| [`docs/`](docs/) | вимоги, контракт, простежуваність, AI-журнал, [звіт](docs/lab-04.md) |
| [`reports/lr4/`](reports/lr4/) | результати прогонів |

Звіт: `docs/lab-04.txt`, докладніше — `docs/lab-04.md`. Звіт до попередньої версії (класифікація технічних заявок)
лишився в історії Git, коміт `a7c6e44`.

## Запуск (Windows PowerShell)

```powershell
cd lab4
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m scripts.evaluate_triage
python -m uvicorn app.main:create_app --factory --host 127.0.0.1
```

Swagger: http://127.0.0.1:8000/docs. Успадкований набір T1 і тести ЛР4 запускаються разом.

## Демонстрація у Swagger

1. `POST /auth/register`, `POST /auth/login`; токен вставте в Authorize.
2. `POST /cases` з `{"title":"Вступ"}`. Запам'ятайте `id`.
3. `PUT /cases/{case_id}/letter` з `{"text":"Подайте оригінал атестата та довідку 086/о до 12 березня 2027 року."}`.
4. `POST /cases/{case_id}/triage?today=2027-03-01`. Очікуйте два документи, дедлайн 2027-03-12, `high`.
5. `GET /cases/{case_id}`: дедлайн не змінився. Зберегти його можна через `PATCH`.

## Режими

| Змінна | Значення |
|---|---|
| `PAPERTRAIL_TRIAGE_PROVIDER` | `disabled` (правила, типово) або `mock` |
| `PAPERTRAIL_TRIAGE_ALGORITHM` | `basic` (типово) або `agent` |
| `PAPERTRAIL_MOCK_SCENARIO` | `valid`, `invalid`, `timeout`; для агента ще `lookup` |

```powershell
$env:PAPERTRAIL_TRIAGE_PROVIDER='mock'
$env:PAPERTRAIL_TRIAGE_ALGORITHM='agent'
$env:PAPERTRAIL_MOCK_SCENARIO='lookup'
python -m uvicorn app.main:create_app --factory --host 127.0.0.1
```

Двійник повертає задану відповідь і сам лист не аналізує.

## Правила

- **Дата.** Формати `15.03.2027`, `2027-03-15`, `15 березня 2027 року`, `15 березня`. Без року — найближча до `today`.
- **Роль дати.** «до», «не пізніше», «строк» — `deadline`; «призначено», «запрошуємо», «прийом» — `event`;
  «дійсний до» та решта — `other`.
- **Документи.** Словник назв і шаблон «довідка про …». Невідомих словнику назв правила не знайдуть.
- **Категорія.** Кількість ознак, установа-відправник має більшу вагу; без ознак — `other`.
- **Пріоритет.** Дата до 14 днів або минула — `high`; явно без дій — `low`; решта — `medium`.
- **Картки.** До двох карток за збігами початків слів; за рівності порядок university, visa, employment, other.

## Власні листи й оцінки людини

Файл JSONL, по одному об'єкту в рядку, з полями як у `data/triage-test.jsonl`:

```powershell
python -m scripts.evaluate_triage data\letters-human.jsonl
```

Оцінки п'яти підсумків людина вносить у `docs/summary-review.csv`. Якщо текст підсумку зміниться,
стара оцінка перестане враховуватися.
