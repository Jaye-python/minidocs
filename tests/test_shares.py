def _create(client, headers, title="Shared doc"):
    response = client.post("/api/documents", json={"title": title}, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_grant_view_and_edit_lifecycle(client, alice_headers, bob_headers):
    doc = _create(client, alice_headers)

    # Grant edit.
    granted = client.post(
        f"/api/documents/{doc['id']}/shares",
        json={"user_email": "bob@example.com", "permission": "edit"},
        headers=alice_headers,
    )
    assert granted.status_code == 201
    shares = granted.json()
    assert len(shares) == 1
    assert shares[0]["user_email"] == "bob@example.com"
    assert shares[0]["permission"] == "edit"

    # Bob sees it as an editor.
    bob_list = client.get("/api/documents", headers=bob_headers).json()
    shared = [d for d in bob_list if d["id"] == doc["id"]]
    assert shared[0]["role"] == "editor"

    # Change to view.
    share_id = shares[0]["id"]
    changed = client.patch(
        f"/api/documents/{doc['id']}/shares/{share_id}",
        json={"permission": "view"},
        headers=alice_headers,
    )
    assert changed.status_code == 200
    assert changed.json()[0]["permission"] == "view"

    bob_list = client.get("/api/documents", headers=bob_headers).json()
    shared = [d for d in bob_list if d["id"] == doc["id"]]
    assert shared[0]["role"] == "viewer"

    # Revoke.
    revoked = client.delete(
        f"/api/documents/{doc['id']}/shares/{share_id}", headers=alice_headers
    )
    assert revoked.status_code == 200
    assert revoked.json() == []

    bob_list = client.get("/api/documents", headers=bob_headers).json()
    assert all(d["id"] != doc["id"] for d in bob_list)


def test_duplicate_grant_rejected(client, alice_headers):
    doc = _create(client, alice_headers)
    payload = {"user_email": "bob@example.com", "permission": "view"}
    first = client.post(f"/api/documents/{doc['id']}/shares", json=payload, headers=alice_headers)
    assert first.status_code == 201
    second = client.post(f"/api/documents/{doc['id']}/shares", json=payload, headers=alice_headers)
    assert second.status_code == 409


def test_grant_to_owner_rejected(client, alice_headers):
    doc = _create(client, alice_headers)
    response = client.post(
        f"/api/documents/{doc['id']}/shares",
        json={"user_email": "alice@example.com", "permission": "view"},
        headers=alice_headers,
    )
    assert response.status_code == 400


def test_grant_to_unknown_user_rejected(client, alice_headers):
    doc = _create(client, alice_headers)
    response = client.post(
        f"/api/documents/{doc['id']}/shares",
        json={"user_email": "ghost@example.com", "permission": "view"},
        headers=alice_headers,
    )
    assert response.status_code == 404


def test_share_management_is_owner_only(client, alice_headers, bob_headers):
    doc = _create(client, alice_headers)
    grant = client.post(
        f"/api/documents/{doc['id']}/shares",
        json={"user_email": "bob@example.com", "permission": "edit"},
        headers=alice_headers,
    ).json()

    assert (
        client.get(f"/api/documents/{doc['id']}/shares", headers=bob_headers).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/documents/{doc['id']}/shares/{grant[0]['id']}",
            json={"permission": "view"},
            headers=bob_headers,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/documents/{doc['id']}/shares/{grant[0]['id']}",
            headers=bob_headers,
        ).status_code
        == 404
    )


def test_updating_wrong_share_returns_404(client, alice_headers):
    doc = _create(client, alice_headers)
    response = client.patch(
        f"/api/documents/{doc['id']}/shares/12345",
        json={"permission": "view"},
        headers=alice_headers,
    )
    assert response.status_code == 404
