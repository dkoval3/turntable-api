"""Who may use each endpoint, and what no endpoint may reveal."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.domain.parties.standings import Standing
from app.models import Account, Party
from tests.conftest import Database, logged_in_device, new_device
from tests.routers.conftest import ENDPOINTS, STREAM, USERS, Connect, Endpoint

ADMIN_ENDPOINTS = [endpoint for endpoint in ENDPOINTS if endpoint.admin_only]
WITH_AN_ID = [endpoint for endpoint in ENDPOINTS if "{" in endpoint.path]


def add_party_for(
    endpoint: Endpoint, database: Database, admin: Account, sam: Account
) -> Party:
    """A Party in which the endpoint would succeed, if the right person used it."""
    party = database.add_party(admin, ended=not endpoint.party_is_active)
    database.add_participation(party, sam, endpoint.standing)
    return party


# 401 (FR-029)


@pytest.mark.parametrize("cookie", [None, "unknown"])
@pytest.mark.parametrize("endpoint", [*ENDPOINTS, STREAM], ids=str)
def test_a_login_is_required(
    app: FastAPI,
    admin: Account,
    sam: Account,
    database: Database,
    endpoint: Endpoint,
    cookie: str | None,
) -> None:
    party = add_party_for(endpoint, database, admin, sam)
    before = database.party_rows()
    client = new_device(app)
    if cookie is not None:
        client.cookies.set("turntable_login", cookie, domain="testserver.local", path="/")

    # Streamed, so that live updates opened by mistake fail here instead of never finishing.
    with client.stream(
        endpoint.method, endpoint.url(party.id, sam.id), json=endpoint.body
    ) as response:
        assert response.status_code == 401
        assert "turntable_login" not in response.headers.get("set-cookie", "")
    assert database.party_rows() == before


@pytest.mark.parametrize("endpoint", [*ENDPOINTS, STREAM], ids=str)
def test_a_missing_login_is_reported_before_anything_else(
    app: FastAPI, database: Database, endpoint: Endpoint
) -> None:
    """Unreadable JSON, invalid IDs and no active Party."""
    client = new_device(app)

    with client.stream(
        endpoint.method,
        endpoint.url("not-an-id", "not-an-id"),
        content=b"{",
        headers={"content-type": "application/json"},
    ) as response:
        assert response.status_code == 401


# 403 (FR-030 and SC-006)


@pytest.mark.parametrize("in_the_party", [False, True])
@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=str)
def test_only_the_admin_may_use_admin_endpoints(
    app: FastAPI,
    admin: Account,
    sam: Account,
    database: Database,
    endpoint: Endpoint,
    in_the_party: bool,
) -> None:
    party = add_party_for(endpoint, database, admin, sam)
    alex = database.add_account("alex")
    standing: Standing = "member" if in_the_party else "none"
    database.add_participation(party, alex, standing)
    client = logged_in_device(app, database, alex)
    before = database.party_rows()

    response = client.request(
        endpoint.method, endpoint.url(party.id, sam.id), json=endpoint.body
    )

    assert response.status_code == 403
    assert isinstance(response.json()["detail"], str)
    assert database.party_rows() == before


@pytest.mark.parametrize("endpoint", ADMIN_ENDPOINTS, ids=str)
def test_not_being_the_admin_is_reported_before_an_invalid_request(
    sam_client: TestClient, endpoint: Endpoint
) -> None:
    response = sam_client.request(
        endpoint.method, endpoint.url("not-an-id", "not-an-id"), content=b"{"
    )

    assert response.status_code == 403


# Requests that are allowed


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=str)
def test_success_renews_the_login(
    app: FastAPI, admin: Account, sam: Account, database: Database, endpoint: Endpoint
) -> None:
    party = add_party_for(endpoint, database, admin, sam)
    client = logged_in_device(app, database, admin if endpoint.admin_only else sam)

    response = client.request(
        endpoint.method, endpoint.url(party.id, sam.id), json=endpoint.body
    )

    assert response.status_code == endpoint.success
    assert response.headers["set-cookie"].startswith("turntable_login=")


@pytest.mark.parametrize("endpoint", WITH_AN_ID, ids=str)
def test_invalid_ids(
    app: FastAPI, admin: Account, sam: Account, database: Database, endpoint: Endpoint
) -> None:
    party = add_party_for(endpoint, database, admin, sam)
    client = logged_in_device(app, database, admin if endpoint.admin_only else sam)
    before = database.party_rows()

    urls = {"party_id": endpoint.url("not-an-id", sam.id)}
    if "{account_id}" in endpoint.path:
        urls["account_id"] = endpoint.url(party.id, "not-an-id")
    for field, url in urls.items():
        response = client.request(endpoint.method, url, json=endpoint.body)
        assert response.status_code == 422
        assert [problem["field"] for problem in response.json()["detail"]] == [field]
    assert database.party_rows() == before


# Email addresses (FR-031 and SC-008)


@pytest.mark.parametrize("endpoint", ENDPOINTS, ids=str)
def test_no_response_contains_an_email_address(
    app: FastAPI, admin: Account, sam: Account, database: Database, endpoint: Endpoint
) -> None:
    party = add_party_for(endpoint, database, admin, sam)
    client = logged_in_device(app, database, admin if endpoint.admin_only else sam)

    response = client.request(
        endpoint.method, endpoint.url(party.id, sam.id), json=endpoint.body
    )

    assert response.status_code == endpoint.success  # an error would prove nothing
    assert "@" not in response.text
    assert "email" not in response.text


def test_no_live_event_contains_an_email_address(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    database.add_participation(party, sam, "member")

    admin_stream, sam_stream = connect(admin_client), connect(sam_client)
    events = [admin_stream.next(), admin_stream.next(), sam_stream.next()]

    assert [name for name, _ in events] == ["party", "users", "party"]
    assert "sam" in str(events[1])
    assert "@" not in str(events)
    assert "email" not in str(events)


def test_no_error_contains_an_email_address(
    admin_client: TestClient, sam_client: TestClient, sam: Account, party: Party
) -> None:
    refused = {
        403: sam_client.get(USERS),
        409: admin_client.post(f"/api/v1/parties/{party.id}/users/{sam.id}/approve"),
        422: admin_client.patch(f"/api/v1/parties/{party.id}", json={"name": ""}),
    }

    for status, response in refused.items():
        assert response.status_code == status
        assert "@" not in response.text
