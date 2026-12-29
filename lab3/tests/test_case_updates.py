"""Зріз C: часткове редагування справи й зміна статусу (T10–T13)."""

from __future__ import annotations

import pytest

from app.models import Case

CASES = "/api/v1/cases"
STATUSES = ["PREPARING", "SUBMITTED", "IN_REVIEW", "APPROVED", "REJECTED", "CANCELLED"]

# Матриця з lab1/docs/requirements.md, розділ 2.2, записана окремо від коду сервісу.
# D-05: усі переходи дозволені, повторний статус не змінює даних.
MATRIX = {
    "PREPARING": "=✓✓✓✓✓",
    "SUBMITTED": "✓=✓✓✓✓",
    "IN_REVIEW": "✓✓=✓✓✓",
    "APPROVED": "✓✓✓=✓✓",
    "REJECTED": "✓✓✓✓=✓",
    "CANCELLED": "✓✓✓✓✓=",
}
TERMINAL = {"APPROVED", "REJECTED", "CANCELLED"}


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    return error


@pytest.fixture
def make_case(client, auth, db):
    def _make(title="Справа", deadline="2026-11-30", status="PREPARING") -> int:
        payload = {"title": title}
        if deadline is not None:
            payload["deadline"] = deadline
        case_id = client.post(CASES, json=payload, headers=auth).json()["id"]
        if status != "PREPARING":
            db.get(Case, case_id).status = status
            db.commit()
        return case_id

    return _make


def stored(db, case_id) -> Case:
    db.expire_all()
    return db.get(Case, case_id)


def snapshot(db, case_id) -> tuple:
    case = stored(db, case_id)
    return (case.title, case.deadline, case.status, case.updated_at)


# --- T10 ---------------------------------------------------------------------


def test_t10_patch_title_keeps_deadline(client, auth, make_case):
    case_id = make_case(title="Стара", deadline="2026-11-30")
    response = client.patch(f"{CASES}/{case_id}", json={"title": "  Нова  "}, headers=auth)
    assert response.status_code == 200
    assert response.json()["title"] == "Нова"
    assert response.json()["deadline"] == "2026-11-30"


def test_t10_patch_deadline_keeps_title(client, auth, make_case):
    case_id = make_case(title="Назва", deadline="2026-11-30")
    response = client.patch(f"{CASES}/{case_id}", json={"deadline": "2027-01-15"}, headers=auth)
    assert response.status_code == 200
    assert (response.json()["title"], response.json()["deadline"]) == ("Назва", "2027-01-15")


def test_t10_null_deadline_clears_it(client, auth, make_case):
    case_id = make_case(deadline="2026-11-30")
    response = client.patch(f"{CASES}/{case_id}", json={"deadline": None}, headers=auth)
    assert response.status_code == 200 and response.json()["deadline"] is None
    assert client.get(f"{CASES}/{case_id}", headers=auth).json()["deadline"] is None


def test_t10_patch_both_fields(client, auth, make_case):
    case_id = make_case()
    response = client.patch(
        f"{CASES}/{case_id}", json={"title": "Обидва", "deadline": "2026-12-12"}, headers=auth
    )
    assert response.status_code == 200
    assert (response.json()["title"], response.json()["deadline"]) == ("Обидва", "2026-12-12")


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": ""},
        {"title": "   "},
        {"title": 7},
        {"deadline": "2026-13-01"},
        {"deadline": "завтра"},
        {"deadline": 5},
        {"status": "SUBMITTED"},
        {"id": 5},
        {"owner_id": 2},
        {"created_at": "2026-01-01T00:00:00Z"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"title": "Нова", "unknown": 1},
    ],
)
def test_t10_invalid_patch_is_422_and_changes_nothing(client, auth, db, make_case, payload):
    case_id = make_case()
    before = snapshot(db, case_id)
    response = client.patch(f"{CASES}/{case_id}", json=payload, headers=auth)
    assert_error(response, 422, "VALIDATION_ERROR")
    assert snapshot(db, case_id) == before


def test_t10_patch_unknown_or_foreign_case_is_404(client, auth, make_user, make_case):
    other = make_user("other@example.com")
    foreign = client.post(CASES, json={"title": "Чужа"}, headers=other).json()["id"]
    missing = client.patch(f"{CASES}/999", json={"title": "X"}, headers=auth)
    foreign_resp = client.patch(f"{CASES}/{foreign}", json={"title": "X"}, headers=auth)
    assert_error(missing, 404, "NOT_FOUND")
    assert missing.json() == foreign_resp.json()
    # перевірка власника йде раніше за валідацію тіла (розділ 4 контракту даних)
    assert_error(client.patch(f"{CASES}/{foreign}", json={}, headers=auth), 404, "NOT_FOUND")


# --- T11 ---------------------------------------------------------------------


def test_t11_valid_title_with_invalid_deadline_changes_nothing(client, auth, db, make_case):
    case_id = make_case(title="Стара", deadline="2026-11-30")
    before = snapshot(db, case_id)
    response = client.patch(
        f"{CASES}/{case_id}", json={"title": "Нова", "deadline": "2026-02-30"}, headers=auth
    )
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert [d["field"] for d in error["details"]] == ["deadline"]
    assert snapshot(db, case_id) == before


def test_t11_invalid_title_with_valid_deadline_changes_nothing(client, auth, db, make_case):
    case_id = make_case(title="Стара", deadline="2026-11-30")
    before = snapshot(db, case_id)
    response = client.patch(
        f"{CASES}/{case_id}", json={"title": "  ", "deadline": "2027-01-01"}, headers=auth
    )
    assert_error(response, 422, "VALIDATION_ERROR")
    assert snapshot(db, case_id) == before


@pytest.mark.parametrize("terminal", sorted(TERMINAL))
@pytest.mark.parametrize("payload", [{"title": "Нова"}, {"deadline": None}, {"title": "Справа"}])
def test_t11_patch_in_terminal_status_is_allowed(
    client, auth, db, make_case, terminal, payload
):
    case_id = make_case(title="Справа", deadline="2026-11-30", status=terminal)
    before = snapshot(db, case_id)
    response = client.patch(f"{CASES}/{case_id}", json=payload, headers=auth)
    assert response.status_code == 200
    after = snapshot(db, case_id)
    assert after[2] == before[2]
    assert after[0] == payload.get("title", before[0])
    assert response.json()["deadline"] == payload.get("deadline", "2026-11-30")
    if payload == {"title": "Справа"}:
        assert after == before


def test_t11_invalid_input_rejected_in_terminal_status(client, auth, make_case):
    case_id = make_case(status="APPROVED")
    response = client.patch(f"{CASES}/{case_id}", json={"title": None}, headers=auth)
    assert_error(response, 422, "VALIDATION_ERROR")


def test_t11_updated_at_changes_only_on_real_change(client, auth, db, make_case):
    case_id = make_case(title="Назва", deadline="2026-11-30")
    before = stored(db, case_id).updated_at
    client.patch(f"{CASES}/{case_id}", json={"title": "Назва", "deadline": "2026-11-30"}, headers=auth)
    assert stored(db, case_id).updated_at == before
    client.patch(f"{CASES}/{case_id}", json={"title": "Інша"}, headers=auth)
    assert stored(db, case_id).updated_at > before


# --- T12 ---------------------------------------------------------------------


@pytest.mark.parametrize("current", STATUSES)
@pytest.mark.parametrize("requested", STATUSES)
def test_t12_transition_matrix(client, auth, db, make_case, current, requested):
    mark = MATRIX[current][STATUSES.index(requested)]
    case_id = make_case(status=current)
    before = snapshot(db, case_id)
    response = client.patch(f"{CASES}/{case_id}/status", json={"status": requested}, headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == requested
    assert stored(db, case_id).status == requested
    if mark == "=":
        assert snapshot(db, case_id) == before
    else:
        assert stored(db, case_id).updated_at > before[3]


def test_t12_allowed_transition_updates_updated_at_and_response(client, auth, db, make_case):
    case_id = make_case()
    before = stored(db, case_id).updated_at
    response = client.patch(f"{CASES}/{case_id}/status", json={"status": "SUBMITTED"}, headers=auth)
    assert response.status_code == 200 and response.json()["status"] == "SUBMITTED"
    assert stored(db, case_id).updated_at > before


def test_t12_full_happy_path_preparing_to_approved(client, auth, make_case):
    case_id = make_case()
    for status in ("SUBMITTED", "IN_REVIEW", "APPROVED"):
        response = client.patch(f"{CASES}/{case_id}/status", json={"status": status}, headers=auth)
        assert response.json()["status"] == status


# --- T13 ---------------------------------------------------------------------


@pytest.mark.parametrize("status", STATUSES)
def test_t13_repeating_current_status_is_200_and_changes_nothing(client, auth, db, make_case, status):
    case_id = make_case(status=status)
    before = snapshot(db, case_id)
    response = client.patch(f"{CASES}/{case_id}/status", json={"status": status}, headers=auth)
    assert response.status_code == 200 and response.json()["status"] == status
    assert snapshot(db, case_id) == before


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": "DONE"},
        {"status": "submitted"},
        {"status": ""},
        {"status": None},
        {"status": 1},
        {"status": "SUBMITTED", "title": "X"},
        {"title": "X"},
    ],
)
def test_t13_invalid_status_body_is_422_and_changes_nothing(client, auth, db, make_case, payload):
    case_id = make_case()
    before = snapshot(db, case_id)
    response = client.patch(f"{CASES}/{case_id}/status", json=payload, headers=auth)
    assert_error(response, 422, "VALIDATION_ERROR")
    assert snapshot(db, case_id) == before


def test_t13_status_of_unknown_or_foreign_case_is_404(client, auth, make_user):
    other = make_user("other@example.com")
    foreign = client.post(CASES, json={"title": "Чужа"}, headers=other).json()["id"]
    for case_id in (999, foreign):
        response = client.patch(f"{CASES}/{case_id}/status", json={"status": "SUBMITTED"}, headers=auth)
        assert_error(response, 404, "NOT_FOUND")
    assert client.get(f"{CASES}/{foreign}", headers=other).json()["status"] == "PREPARING"


def test_t13_status_can_not_be_changed_via_general_patch(client, auth, make_case):
    case_id = make_case()
    assert client.patch(f"{CASES}/{case_id}", json={"status": "SUBMITTED"}, headers=auth).status_code == 422
    assert client.get(f"{CASES}/{case_id}", headers=auth).json()["status"] == "PREPARING"


@pytest.mark.parametrize("method_path", [("patch", ""), ("patch", "/status")])
def test_t13_patch_routes_require_token(client, make_case, method_path):
    case_id = make_case()
    method, suffix = method_path
    response = getattr(client, method)(f"{CASES}/{case_id}{suffix}", json={"status": "SUBMITTED"})
    assert_error(response, 401, "AUTH_REQUIRED")


@pytest.mark.parametrize(
    "suffix,payload",
    [("", {"title": "Змінена", "deadline": None}), ("/status", {"status": "APPROVED"})],
)
def test_review_patch_unknown_query_is_atomic(client, auth, make_case, db, suffix, payload):
    case_id = make_case()
    url = f"{CASES}/{case_id}"
    before = client.get(url, headers=auth).json()
    before_db = snapshot(db, case_id)
    response = client.patch(f"{url}{suffix}?unexpected=1", json=payload, headers=auth)
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert error["details"][0]["field"] == "unexpected"
    assert client.get(url, headers=auth).json() == before
    assert snapshot(db, case_id) == before_db


def test_review_unknown_query_does_not_override_auth_or_ownership(client, auth, make_case, make_user):
    case_id = make_case()
    url = f"{CASES}/{case_id}?unexpected=1"
    body = {"title": "Змінена"}
    assert client.patch(url, json=body).status_code == 401
    other = make_user("other@example.com")
    assert client.patch(url, json=body, headers=other).status_code == 404
    assert client.patch(f"{CASES}/99999?unexpected=1", json=body, headers=auth).status_code == 404


# --- Порядок перевірок: токен (401) → власник (404) → тіло (422) --------------

BAD_BODIES = ["{", "", "null", "[1]", "42", '"text"', "[" * 100_000]


@pytest.mark.parametrize("raw", BAD_BODIES, ids=range(len(BAD_BODIES)))
@pytest.mark.parametrize("suffix", ["", "/status"])
def test_t13_bad_body_is_checked_after_token_and_owner(client, auth, make_user, make_case, suffix, raw):
    own = make_case()
    other = make_user("other@example.com")
    foreign = client.post(CASES, json={"title": "Чужа"}, headers=other).json()["id"]
    json_type = {"Content-Type": "application/json"}

    def patch(case_id, headers):
        return client.patch(f"{CASES}/{case_id}{suffix}", content=raw, headers={**json_type, **headers})

    assert_error(patch(own, {}), 401, "AUTH_REQUIRED")
    assert_error(patch(foreign, auth), 404, "NOT_FOUND")
    assert_error(patch(own, auth), 422, "VALIDATION_ERROR")


def test_t07_create_with_malformed_body_requires_token_first(client, auth):
    headers = {"Content-Type": "application/json"}
    assert_error(client.post(CASES, content="{", headers=headers), 401, "AUTH_REQUIRED")
    assert_error(client.post(CASES, content="{", headers={**headers, **auth}), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize("content_type", [None, "text/plain"])
def test_t07_body_must_be_declared_as_json(client, auth, content_type):
    headers = dict(auth) if content_type is None else {**auth, "Content-Type": content_type}
    response = client.post(CASES, content='{"title": "A"}', headers=headers)
    assert_error(response, 422, "VALIDATION_ERROR")
