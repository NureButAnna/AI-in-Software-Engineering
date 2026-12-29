# Лабораторна робота № 4 — PaperTrail

AI-компонент первинного опрацювання звернень: правила, MockLLM, fallback та обмежений агент. Продовження `lab3/` з повним T1. 29.12.2026 перенесено виправлення й регресійні тести ЛР2; у test_t22_openapi_documentation_is_available додано нові маршрути. FR-14 — адаптація FR-08 методички (FR-08 PaperTrail зайнята чеклістом).

| Шлях | Вміст |
|---|---|
| `app/` | Успадкований API + triage, провайдер, контекст справи |
| `tests/` | T1 та `test_lr4_triage.py` |
| `data/` | Оригінальні 4 dev / 20 test, 4 картки; 20 + 20 перефразованих заявок |
| `scripts/evaluate_triage.py` | Відтворення експерименту |
| [`docs/`](docs/) | Вимоги, контракт, простежуваність, AI-журнал, звіт і захист |
| [`reports/lr4/`](reports/lr4/) | Фактичні CSV/JSON, логи тестів та оцінювання |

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

`requirements.txt` — версії, на яких фактично виконано перевірку; історичний `requirements-lock.txt` успадковано без змін. Для Linux/macOS активуйте `source .venv/bin/activate`. Після встановлення залежностей мережа не потрібна. Swagger: http://127.0.0.1:8000/docs.

## Демонстрація через Swagger

1. `POST /api/v1/auth/register` з email та паролем від 8 символів. `POST /api/v1/auth/login`; скопіюйте access_token в Authorize (без префікса Bearer).
2. `POST /api/v1/cases` з `{"title":"Навчальна заявка"}`. Запам'ятайте id.
3. `PUT /api/v1/cases/{case_id}/triage-context`: `{"description":"Колір рамки кнопки відрізняється від макета. Кнопка та всі інші функції працюють.","priority":"medium"}`.
4. GET справи та контексту. `POST /api/v1/cases/{case_id}/triage` без тіла. Очікуйте frontend/low, rule_based, disabled, needs_review=true. Повторіть GET — пріоритет medium, дані не змінені.
5. За згодою користувача повторіть PUT контексту з priority=low.

## Mock та агент

Зупиніть сервер, встановіть змінні, перезапустіть тією самою командою:

```powershell
$env:PAPERTRAIL_TRIAGE_PROVIDER='mock'
$env:PAPERTRAIL_TRIAGE_ALGORITHM='basic'
$env:PAPERTRAIL_MOCK_SCENARIO='valid'
python -m uvicorn app.main:create_app --factory --host 127.0.0.1
```

`valid` — сценарна frontend/low; `invalid` — пошкоджений JSON; `timeout` — імітація тайм-ауту. Для агента `PAPERTRAIL_TRIAGE_ALGORITHM='agent'` і `PAPERTRAIL_MOCK_SCENARIO='valid'` (finish) або `'lookup'` (C-ACCOUNT → finish; для TRI-13). Двійник демонструє задані відповіді, а не самостійно класифікує. Для незалежного оцінювання використовуйте disabled. Точні сценарії через HTTP та перевірка повної БД: `python -m pytest -q tests/test_lr4_triage.py`. Агентні парні прогони: `python -m scripts.evaluate_triage`.

## Правила та обмеження

Пошук рахує збіги префіксів слів у назві/описі, бере до двох карток у порядку балів, при рівності account/backend/frontend/other; без збігів C-OTHER. Категорія визначається ознаками доступу (пріоритет над API), потім сервера, інтерфейсу, інакше other. Втрата даних, порушення доступу, повна недоступність для всіх або без обходу — high; косметика, побажання чи відсутність впливу — low; решта — medium. Заперечення («втрати даних немає») враховуються. Summary — обмежений витяг з опису, а не виконання інструкцій. На контрольних перефразуваннях AI правильний пріоритет у 16 із 20, на п'яти заявках людини — у 2 із 5. Не гарантує коректності на нових заявках чи видалення ін'єкцій із summary. Правила перенесені з попереднього прототипу, який уже використовував відкриті TRI; результати не є незалежною сліпою оцінкою.

Валідація строгим Pydantic, ліміт 4096 UTF-8 байтів. Реальна LLM не підключена, її якість/ціна/час N/A. Mock не має SQL/файлових операцій; агенту доступна лише картка зі сталого списку. Усі результати відтворювані, таймінги змінюються.

## Перевірка на власних заявках

Створіть файл JSONL, по одному об'єкту в рядку: `id`, `title`, `description`, `expected_category`, `expected_priority`. Мітки поставте до запуску:

```powershell
python -m scripts.evaluate_triage data\my-cases.jsonl
```

Оцінки підсумків людина вносить у `docs/summary-review.csv`: усі шість порожніх колонок. Якщо текст підсумку зміниться, стара оцінка перестане враховуватися.
