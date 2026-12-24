import html
from pathlib import Path

import markdown as markdown_lib
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Document, DocumentShare, SharePermission, User
from app.schemas import (
    DocumentCreate,
    DocumentOut,
    DocumentUpdate,
    ShareCreate,
    ShareOut,
    ShareUpdate,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {".txt", ".md"}


def _document_out(doc: Document, role: str) -> DocumentOut:
    role_label = {"owner": "owner", "edit": "editor", "view": "viewer"}.get(role, role)
    return DocumentOut(
        id=doc.id,
        title=doc.title,
        content_html=doc.content_html,
        role=role_label,
        owner_email=doc.owner.email,
        updated_at=doc.updated_at,
    )


def get_role(doc: Document, user: User) -> str | None:
    if doc.owner_id == user.id:
        return "owner"
    for share in doc.shares:
        if share.user_id == user.id:
            return share.permission.value
    return None


def _load_document_or_404(db: Session, user: User, document_id: int) -> tuple[Document, str]:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    role = get_role(doc, user)
    if role is None or role not in ("owner", "edit", "view"):
        # Hide existence of documents the user cannot access.
        raise HTTPException(status_code=404, detail="Document not found")
    return doc, role


@router.post("", response_model=DocumentOut)
def create_document(
    payload: DocumentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    doc = Document(
        owner_id=current_user.id,
        title=(payload.title or "Untitled document").strip() or "Untitled document",
        content_html="",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _document_out(doc, "owner")


@router.get("", response_model=list[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    owned = db.scalars(
        select(Document).where(Document.owner_id == current_user.id)
    ).all()
    shared_docs = db.scalars(
        select(Document)
        .join(DocumentShare, DocumentShare.document_id == Document.id)
        .where(DocumentShare.user_id == current_user.id)
    ).all()
    roles = {doc.id: get_role(doc, current_user) or "owner" for doc in owned + shared_docs}
    docs = sorted(set(owned + shared_docs), key=lambda d: d.updated_at, reverse=True)
    return [_document_out(doc, roles[doc.id]) for doc in docs]


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    doc, role = _load_document_or_404(db, current_user, document_id)
    return _document_out(doc, role)


@router.patch("/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: int,
    payload: DocumentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role == "view":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You only have view access to this document",
        )
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=422, detail="Title cannot be empty")
        doc.title = title
    if payload.content_html is not None:
        doc.content_html = payload.content_html
    db.commit()
    db.refresh(doc)
    return _document_out(doc, role)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role != "owner":
        raise HTTPException(status_code=404, detail="Document not found")
    db.delete(doc)
    db.commit()


@router.get("/{document_id}/shares", response_model=list[ShareOut])
def list_shares(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShareOut]:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role != "owner":
        raise HTTPException(status_code=404, detail="Document not found")
    return [
        ShareOut(id=share.id, user_email=share.user.email, permission=share.permission)
        for share in doc.shares
    ]


@router.post("/{document_id}/shares", response_model=list[ShareOut], status_code=201)
def grant_share(
    document_id: int,
    payload: ShareCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShareOut]:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role != "owner":
        raise HTTPException(status_code=404, detail="Document not found")
    target = db.scalar(
        select(User).where(User.email == payload.user_email.lower())
    )
    if target is None:
        raise HTTPException(status_code=404, detail="No user with that email exists")
    if target.id == doc.owner_id:
        raise HTTPException(
            status_code=400, detail="The owner already has full access to this document"
        )
    duplicate = any(share.user_id == target.id for share in doc.shares)
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="This document is already shared with that user; change the existing grant instead",
        )
    db.add(
        DocumentShare(
            document_id=doc.id,
            user_id=target.id,
            permission=payload.permission,
        )
    )
    db.commit()
    db.refresh(doc)
    return [
        ShareOut(id=share.id, user_email=share.user.email, permission=share.permission)
        for share in doc.shares
    ]


def _load_share_or_404(db: Session, doc: Document, share_id: int) -> DocumentShare:
    share = db.get(DocumentShare, share_id)
    if share is None or share.document_id != doc.id:
        raise HTTPException(status_code=404, detail="Share not found")
    return share


@router.patch("/{document_id}/shares/{share_id}", response_model=list[ShareOut])
def update_share(
    document_id: int,
    share_id: int,
    payload: ShareUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShareOut]:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role != "owner":
        raise HTTPException(status_code=404, detail="Document not found")
    share = _load_share_or_404(db, doc, share_id)
    share.permission = payload.permission
    db.commit()
    db.refresh(doc)
    return [
        ShareOut(id=s.id, user_email=s.user.email, permission=s.permission)
        for s in doc.shares
    ]


@router.delete("/{document_id}/shares/{share_id}", response_model=list[ShareOut])
def revoke_share(
    document_id: int,
    share_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ShareOut]:
    doc, role = _load_document_or_404(db, current_user, document_id)
    if role != "owner":
        raise HTTPException(status_code=404, detail="Document not found")
    share = _load_share_or_404(db, doc, share_id)
    db.delete(share)
    db.commit()
    db.refresh(doc)
    return [
        ShareOut(id=s.id, user_email=s.user.email, permission=s.permission)
        for s in doc.shares
    ]


@router.post("/import", response_model=DocumentOut, status_code=201)
def import_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentOut:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail="Unsupported file type. Only .txt and .md files can be imported.",
        )
    raw = file.file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
    if suffix == ".md":
        content_html = markdown_lib.markdown(text, extensions=["extra", "sane_lists"])
    else:
        content_html = (
            html.escape(text).replace("\r\n", "\n").replace("\n", "<br>")
        )
    title = Path(file.filename or "Imported document").stem or "Imported document"
    doc = Document(
        owner_id=current_user.id, title=title[:255], content_html=content_html
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _document_out(doc, "owner")
