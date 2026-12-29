"""Перевірені пропозиції з reports/lr3/t-ai-draft.txt."""

from datetime import datetime

CASES = "/api/v1/cases"


def test_t28_patch_both_fields_persists(client, auth):
    """AC-03.8: обидві зміни доступні після повторного читання."""
    created = client.post(CASES, headers=auth, json={"title": "Початкова"})
    assert created.status_code == 201
    url = f"{CASES}/{created.json()['id']}"
    changes = {"title": "Оновлена", "deadline": "2026-12-12"}
    changed = client.patch(url, headers=auth, json=changes)
    assert changed.status_code == 200
    loaded = client.get(url, headers=auth)
    assert loaded.status_code == 200
    assert all(loaded.json()[key] == value for key, value in changes.items())


def test_t29_repeat_status_keeps_stored_status_and_updated_at(client, auth, monkeypatch):
    """AC-06.4: повтор кінцевого статусу не змінює збереженого стану.

    API віддає час із точністю до секунди, тому годинником керує тест: інакше зайве
    оновлення updated_at у ту саму секунду лишилося б непоміченим.
    """

    def set_clock(day):
        monkeypatch.setattr("app.services.utcnow", lambda: datetime(2026, 12, day, 10, 0))

    def set_status(value):
        response = client.patch(f"{url}/status", headers=auth, json={"status": value})
        assert response.status_code == 200
        loaded = client.get(url, headers=auth)
        assert loaded.status_code == 200
        return response.json(), loaded.json()

    set_clock(1)
    created = client.post(CASES, headers=auth, json={"title": "Повтор"})
    assert created.status_code == 201
    url = f"{CASES}/{created.json()['id']}"

    set_clock(2)
    _, before = set_status("CANCELLED")
    assert (before["status"], before["updated_at"]) == ("CANCELLED", "2026-12-02T10:00:00Z")

    set_clock(3)
    repeated, after = set_status("CANCELLED")
    assert after == before
    assert all(after[key] == value for key, value in repeated.items())

    _, changed = set_status("PREPARING")  # контроль: справжня зміна час оновлює
    assert changed["updated_at"] == "2026-12-03T10:00:00Z"
