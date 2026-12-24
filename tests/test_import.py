import io

MARKDOWN_FILE = b"""# Release Notes

Some **bold** and *italic* text.

- first item
- second item

1. numbered one
2. numbered two
"""


def _upload(client, headers, filename, content):
    return client.post(
        "/api/documents/import",
        files={"file": (filename, io.BytesIO(content))},
        headers=headers,
    )


def test_import_markdown_creates_document(client, alice_headers):
    response = _upload(client, alice_headers, "notes.md", MARKDOWN_FILE)
    assert response.status_code == 201
    doc = response.json()
    assert doc["title"] == "notes"
    assert doc["role"] == "owner"
    assert "<h1>Release Notes</h1>" in doc["content_html"]
    assert "<strong>bold</strong>" in doc["content_html"]
    assert "<em>italic</em>" in doc["content_html"]
    assert "<li>first item</li>" in doc["content_html"]

    # The created document is immediately readable through the normal API.
    fetched = client.get(f"/api/documents/{doc['id']}", headers=alice_headers)
    assert fetched.status_code == 200
    assert fetched.json()["content_html"] == doc["content_html"]


def test_import_txt_escapes_html_and_keeps_line_breaks(client, alice_headers):
    content = "line one\n<script>alert(1)</script>\nline three\n"
    response = _upload(client, alice_headers, "readme.txt", content.encode("utf-8"))
    assert response.status_code == 201
    doc = response.json()
    assert doc["title"] == "readme"
    assert "<script>" not in doc["content_html"]
    assert "&lt;script&gt;" in doc["content_html"]
    assert "line one<br>" in doc["content_html"]


def test_import_rejects_docx(client, alice_headers):
    response = _upload(client, alice_headers, "report.docx", b"PK\x03\x04notreally")
    assert response.status_code == 422
    assert ".txt" in response.json()["detail"] and ".md" in response.json()["detail"]


def test_import_rejects_other_types(client, alice_headers):
    response = _upload(client, alice_headers, "image.png", b"\x89PNG")
    assert response.status_code == 422


def test_import_requires_auth(client):
    response = client.post(
        "/api/documents/import", files={"file": ("a.md", io.BytesIO(b"# x"))}
    )
    assert response.status_code == 401
