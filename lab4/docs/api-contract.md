# API-контракт — доповнення ЛР4

Успадкований контракт: [ЛР1](../../lab1/docs/api-contract.md). Префікс `/api/v1`, Bearer-токен, форма помилок `{"error":{"code":"...","message":"...","details":[]}}` збережені. Усі три нові маршрути захищені перевіркою власника. Порядок перевірок: токен (401) → власник (404) → query й тіло (422); невідомі query-параметри відхиляються.

Номери API-37–API-39 продовжують реєстр ЛР1 (API-01–API-36). До 29.12.2026 тут було API-11–API-13, що збігалося з маршрутами задач у ЛР1.

## API-37 — POST /api/v1/cases/{case_id}/triage

Тіло відсутнє. Ідентифікатор додатний. 401 — немає валідного токена, 404 — справа відсутня або чужа (до створення провайдера), 422 — некоректний ID. Для власної справи — 200 навіть за збоїв провайдера.

```json
{"case_id":1,"suggestion":{"category":"frontend","priority":"low","summary":"Колір рамки відрізняється від макета."},"source":"mock","fallback_used":false,"error_code":null,"needs_review":true,"retrieved_card_ids":["C-FRONTEND"],"latency_ms":0.1}
```

- suggestion: рівно category (frontend/backend/account/other), priority (low/medium/high), summary (рядок 1–160 символів після trim). Сторонні поля заборонено; raw <=4096 байтів UTF-8.
- source: mock/rule_based; fallback_used true та error_code disabled/invalid_output/timeout/unavailable при переході на правила. За успіху false/null.
- retrieved_card_ids: лише фактично передані тексти, порядок передачі; latency_ms >=0 (час сервісу без HTTP/SQL). needs_review завжди true. Внутрішні дії та лічильники пишуться в трасу, не в HTTP-відповідь.
- Не змінює справу, пов'язані записи або контекст. Відмінність від прикладу методички: case_id замість issue_id, Bearer auth, ресурс cases.

## API-38 — PUT /api/v1/cases/{case_id}/triage-context

Окремий ручний запис власником; 200. Тіло `{"description":"Текст звернення","priority":"medium"}`. Строга схема: 1–4000 символів опису після trim, priority low/medium/high (за замовчуванням medium); зайві поля відхиляються 422. 401/404 як вище, раніше за перевірку тіла. Заміщує контекст, не змінює поля Case.

## API-39 — GET /api/v1/cases/{case_id}/triage-context

200 з description та priority; якщо контекст не створено, повертає порожній опис і medium. 401/404 як вище. Контекст видаляється каскадно зі справою. Старі дев'ять маршрутів не змінені.
