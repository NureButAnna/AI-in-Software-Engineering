# API-контракт — доповнення ЛР4 (FR-13)

Успадкований контракт: [ЛР1](../../lab1/docs/api-contract.md). Префікс `/api/v1`, Bearer-токен і форма
помилок ті самі. Порядок перевірок: токен (401) → власник (404) → query й тіло (422). Номери
продовжують реєстр ЛР1, який закінчується на API-36.

## API-37 — POST /api/v1/cases/{case_id}/triage?today=РРРР-ММ-ДД

Рекомендація за збереженим листом. Тіла немає. `today` обов'язковий: «сьогодні» передає клієнт, як в API-10.
Для власної справи — 200 навіть за збою провайдера. Нічого не змінює.

```json
{
  "case_id": 1,
  "suggestion": {
    "category": "visa",
    "priority": "medium",
    "summary": "Посольство просить лист про зарахування. Дедлайн: 15.05.2027.",
    "documents": ["лист про зарахування"],
    "dates": [{"date": "2027-05-15", "kind": "deadline"}],
    "deadline": "2027-05-15"
  },
  "source": "mock",
  "fallback_used": false,
  "error_code": null,
  "needs_review": true,
  "retrieved_card_ids": ["C-UNIVERSITY", "C-VISA"],
  "latency_ms": 0.1
}
```

- `suggestion` має рівно шість полів. `deadline` мусить бути серед `dates` із `kind=deadline`. Зайві поля,
  неіснуючі дати й невідомі значення відхиляються. Ліміт сирої відповіді — 4096 байтів UTF-8.
- `source`: `mock` або `rule_based`. `error_code`: `null`, `disabled`, `timeout`, `unavailable`, `invalid_output`.
- `retrieved_card_ids` — лише картки, текст яких справді передано провайдеру.

## API-38 — PUT /api/v1/cases/{case_id}/letter

Зберегти або замінити текст листа. Тіло `{"text": "..."}`, 1–4000 символів без крайніх пробілів. 200.

## API-39 — GET /api/v1/cases/{case_id}/letter

200, `{"text": "..."}`; якщо листа немає — порожній рядок. Лист видаляється разом зі справою.
