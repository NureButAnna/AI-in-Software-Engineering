"""Регресії для оновлених правил D-05 і R-18 із ЛР1."""

import pytest

CASES = "/api/v1/cases"


def test_reopening_and_editing_terminal_case(client, auth):
    created = client.post(CASES, headers=auth, json={"title": "Стара"})
    assert created.status_code == 201
    url = f"{CASES}/{created.json()['id']}"
    assert client.patch(f"{url}/status", headers=auth, json={"status": "APPROVED"}).status_code == 200
    edited = client.patch(url, headers=auth, json={"title": "Нова"})
    assert edited.status_code == 200
    assert edited.json()["title"] == "Нова"
    reopened = client.patch(f"{url}/status", headers=auth, json={"status": "PREPARING"})
    assert reopened.status_code == 200
    assert client.get(url, headers=auth).json()["status"] == "PREPARING"


@pytest.mark.parametrize("length,expected", [(200, 201), (201, 422)])
def test_case_title_length_after_trimming(client, auth, length, expected):
    response = client.post(CASES, headers=auth, json={"title": " " + "x" * length + " "})
    assert response.status_code == expected


def test_oversized_patch_preserves_case(client, auth):
    created = client.post(CASES, headers=auth, json={"title": "Стара", "deadline": "2026-11-30"})
    assert created.status_code == 201
    url = f"{CASES}/{created.json()['id']}"
    before = client.get(url, headers=auth).json()
    response = client.patch(url, headers=auth, json={"title": "x" * 201, "deadline": "2026-12-01"})
    assert response.status_code == 422
    assert client.get(url, headers=auth).json() == before


@pytest.mark.parametrize("length,expected", [(128, 201), (129, 422)])
def test_password_maximum_length(client, length, expected):
    response = client.post("/api/v1/auth/register", json={"email": "length@example.com", "password": "a" * length})
    assert response.status_code == expected


@pytest.mark.parametrize("length,expected", [(254, 201), (255, 422)])
def test_email_maximum_length_after_trimming(client, length, expected):
    email = "a" * (length - len("@example.com")) + "@example.com"
    response = client.post("/api/v1/auth/register", json={"email": f" {email} ", "password": "password123"})
    assert response.status_code == expected
