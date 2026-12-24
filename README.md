# Mini Docs

A small full-stack document app: rich-text editing, `.txt`/`.md` file import, and
per-user document sharing, persisted in PostgreSQL.

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, PyJWT, passlib/bcrypt.
- **Frontend**: React 18 (Vite, TypeScript), Quill 2 rich-text editor.

## Features

- **Documents** - create, rename, edit, save, reopen. Rich text supports bold, italic,
  underline, headings (H1-H3), and bullet/numbered lists via the Quill toolbar.
  Content is stored as HTML in Postgres, so formatting survives refreshes.
- **File upload** - import a `.txt` or `.md` file as a new editable document.
  `.md` is converted to HTML with the Python `markdown` library; `.txt` is imported
  as escaped text with line breaks preserved. **Only `.txt` and `.md` files are
  supported** - this is stated in the UI next to the import control and enforced by
  the backend (HTTP 422 with an explicit message for anything else).
- **Sharing** - the document owner can grant another user **view** or **edit**
  access, change a grant's permission, or revoke it. Shared documents appear in the
  grantee's "Shared with you" section with a `can view`/`can edit` badge. Viewers
  get a read-only editor; editors may change content and title but cannot delete the
  document or manage its shares.

  To try Sharing: sign in as alice, open one of your documents, share it with bob@example.com as "Can edit", then sign out and sign in as bob (demo1234) to see and edit it. Switch the grant to "Can view" as alice and bob's editor becomes read-only.
  
- **Auth** - real login with bcrypt-hashed passwords and signed JWT bearer tokens
  (24h expiry). There is no registration flow; two demo users are seeded
  idempotently at backend startup:
  - `alice@example.com` / `demo1234`
  - `bob@example.com` / `demo1234`

### Permission matrix

| Action                 | Owner | Shared editor | Shared viewer | No access |
| ---------------------- | ----- | ------------- | ------------- | --------- |
| Read document          | yes   | yes           | yes           | 404       |
| Update title/content   | yes   | yes           | 403           | 404       |
| Delete document        | yes   | 404           | 404           | 404       |
| List/manage shares     | yes   | 404           | 404           | 404       |

Inaccessible documents return 404 (not 403) so their existence is not leaked.

## Layout

```
backend/    FastAPI app, SQLAlchemy models, Alembic migrations, pytest suite
frontend/   Vite React app (login, documents list, Quill editor, share panel)
samples/    Example files to exercise the import feature
```

## Setup (local Postgres, Windows)

Prerequisites: Python 3.12, Node 22, a local PostgreSQL server running on
`localhost:5432`, and a virtualenv you can reuse.

1. **Create the database** (once, with `psql`):

   ```
   psql -U postgres -h localhost -c "CREATE DATABASE minidocs;"
   ```

2. **Configure the backend** - copy `backend/.env.example` to `backend/.env` and
   set your real Postgres password and a long random `JWT_SECRET`:

   ```
   DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/minidocs
   JWT_SECRET=some-long-random-string
   ```

3. **Install and run the backend** (from `backend/`, using your venv's python):

   ```
   python -m pip install -r requirements.txt
   alembic upgrade head
   python -m uvicorn app.main:app --port 8000
   ```

   On startup the app seeds `alice` and `bob` automatically (idempotent).

   open http://localhost:5173 and sign in as alice@example.com / demo1234 (or bob@example.com / demo1234). The Vite dev server proxies /api/* to port 8000, so both servers must be running.



4. **Install and run the frontend** (from `frontend/`):

   ```
   npm install
   npm run dev
   ```

   Open http://localhost:5173. The dev server proxies `/api/*` to
   http://127.0.0.1:8000, so no extra CORS or URL configuration is needed.

## Tests

Backend (from `backend/`, with `DATABASE_URL` pointing at a disposable database;
tests use a separate `<db>_test` database and never touch `minidocs`):

```
$env:DATABASE_URL = "postgresql://postgres:YOUR_PASSWORD@localhost:5432/minidocs"
python -m pytest
```

The suite covers health, model round-trips, the Alembic upgrade/downgrade path,
login/JWT behavior and seed idempotency, the full document permission matrix,
the share grant/change/revoke lifecycle with owner-only guards, and `.txt`/`.md`
import including `.docx` rejection.

Frontend (from `frontend/`):

```
npm test        # Vitest: API client auth handling, login page, documents list
npm run build   # TypeScript check + production build
```

## Demo walkthrough

1. Sign in at http://localhost:5173 as `alice@example.com` / `demo1234`.
2. Click **New document**, give it a title, and type content. Use the toolbar to
   apply bold, italic, underline, an H1/H2/H3 heading, and both list types. Content
   autosaves ~1.5s after you stop typing (or press **Save now**); the status next to
   the title shows `Saved`.
3. Refresh the page and reopen the document - formatting is intact.
4. On the documents page click **Import .txt / .md file** and choose
   `samples/release-notes.md` (or `samples/plain-notes.txt`). The imported file
   becomes a new editable document titled after the file. Choosing any other file
   type shows: only `.txt` and `.md` files can be imported.
5. In the editor's **Sharing** panel, share the document with
   `bob@example.com` as **Can edit**.
6. Sign out, sign in as `bob@example.com` / `demo1234`. The document appears under
   **Shared with you** with a `can edit` badge; open it and edit the content.
7. Sign back in as alice and switch bob's grant to **Can view** (or revoke it).
   As bob the document now shows the read-only banner and the editor is disabled
   (or disappears from his list entirely if revoked).
