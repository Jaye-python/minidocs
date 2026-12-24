def _create(client, headers, title="Untitled document"):
    response = client.post("/api/documents", json={"title": title}, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_create_and_get_document(client, alice_headers):
    doc = _create(client, alice_headers, title="Spec draft")
    assert doc["title"] == "Spec draft"
    assert doc["content_html"] == ""
    assert doc["role"] == "owner"
    assert doc["owner_email"] == "alice@example.com"

    fetched = client.get(f"/api/documents/{doc['id']}", headers=alice_headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Spec draft"


def test_create_without_title_uses_default(client, alice_headers):
    doc = _create(client, alice_headers, title=None)
    assert doc["title"] == "Untitled document"


def test_list_shows_only_owned_documents(client, alice_headers, bob_headers):
    _create(client, alice_headers, title="Alice doc")
    _create(client, bob_headers, title="Bob doc")

    alice_list = client.get("/api/documents", headers=alice_headers).json()
    bob_list = client.get("/api/documents", headers=bob_headers).json()
    assert [d["title"] for d in alice_list] == ["Alice doc"]
    assert [d["title"] for d in bob_list] == ["Bob doc"]
    assert all(d["role"] == "owner" for d in alice_list + bob_list)


def test_owner_can_update_title_and_content(client, alice_headers):
    doc = _create(client, alice_headers)
    html = '<h1>Title</h1><p><strong>bold</strong> <em>italic</em> <u>underline</u></p><ol><li>one</li></ol>'
    response = client.patch(
        f"/api/documents/{doc['id']}",
        json={"title": "Renamed", "content_html": html},
        headers=alice_headers,
    )
    assert response.status_code == 200

    fetched = client.get(f"/api/documents/{doc['id']}", headers=alice_headers).json()
    assert fetched["title"] == "Renamed"
    assert fetched["content_html"] == html  # formatting round-trips unchanged


def test_empty_title_rejected(client, alice_headers):
    doc = _create(client, alice_headers)
    response = client.patch(
        f"/api/documents/{doc['id']}", json={"title": "   "}, headers=alice_headers
    )
    assert response.status_code == 422


def test_unknown_document_returns_404(client, alice_headers):
    assert client.get("/api/documents/9999", headers=alice_headers).status_code == 404


def test_owner_delete_removes_document_and_shares(client, alice_headers, bob_headers, db):
    from app.models import DocumentShare, SharePermission

    doc = _create(client, alice_headers)
    grant = client.post(
        f"/api/documents/{doc['id']}/shares",
        json={"user_email": "bob@example.com", "permission": "edit"},
        headers=alice_headers,
    )
    assert grant.status_code == 201

    response = client.delete(f"/api/documents/{doc['id']}", headers=alice_headers)
    assert response.status_code == 204
    assert db.query(DocumentShare).count() == 0
    assert client.get(f"/api/documents/{doc['id']}", headers=alice_headers).status_code == 404


def _grant(client, headers, doc_id, permission):
    return client.post(
        f"/api/documents/{doc_id}/shares",
        json={"user_email": "bob@example.com", "permission": permission},
        headers=headers,
    )


def test_viewer_permissions(client, alice_headers, bob_headers):
    doc = _create(client, alice_headers, title="Viewer doc")
    assert _grant(client, alice_headers, doc["id"], "view").status_code == 201

    # Shared list shows the doc with viewer role.
    bob_list = client.get("/api/documents", headers=bob_headers).json()
    shared = [d for d in bob_list if d["id"] == doc["id"]]
    assert len(shared) == 1 and shared[0]["role"] == "viewer"

    # Can read it.
    assert client.get(f"/api/documents/{doc['id']}", headers=bob_headers).status_code == 200

    # Cannot edit.
    response = client.patch(
        f"/api/documents/{doc['id']}", json={"title": "Nope"}, headers=bob_headers
    )
    assert response.status_code == 403

    # Cannot delete or manage shares (404 hides nothing extra).
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob_headers).status_code == 404
    assert (
        client.get(f"/api/documents/{doc['id']}/shares", headers=bob_headers).status_code
        == 404
    )


def test_editor_permissions(client, alice_headers, bob_headers):
    doc = _create(client, alice_headers, title="Editor doc")
    assert _grant(client, alice_headers, doc["id"], "edit").status_code == 201

    bob_list = client.get("/api/documents", headers=bob_headers).json()
    shared = [d for d in bob_list if d["id"] == doc["id"]]
    assert shared[0]["role"] == "editor"

    # Editors may update content and title.
    response = client.patch(
        f"/api/documents/{doc['id']}",
        json={"title": "Edited by bob", "content_html": "<p>bob was here</p>"},
        headers=bob_headers,
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Edited by bob"

    # Editors cannot delete or manage shares.
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob_headers).status_code == 404
    assert (
        client.post(
            f"/api/documents/{doc['id']}/shares",
            json={"user_email": "alice@example.com", "permission": "view"},
            headers=bob_headers,
        ).status_code
        == 404
    )


def test_stranger_cannot_access_document(client, bob_headers, alice_headers):
    doc = _create(client, alice_headers, title="Private")
    assert client.get(f"/api/documents/{doc['id']}", headers=bob_headers).status_code == 404
    assert (
        client.patch(
            f"/api/documents/{doc['id']}", json={"title": "Hack"}, headers=bob_headers
        ).status_code
        == 404
    )
    assert client.delete(f"/api/documents/{doc['id']}", headers=bob_headers).status_code == 404


def test_documents_require_auth(client):
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/documents", json={}).status_code == 401
