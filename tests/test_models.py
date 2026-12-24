from sqlalchemy import select

from app.models import Document, DocumentShare, SharePermission, User


def test_model_round_trip(db):
    user = db.scalar(select(User).where(User.email == "alice@example.com"))
    doc = Document(owner_id=user.id, title="Round trip", content_html="<p>hello</p>")
    db.add(doc)
    db.commit()
    db.refresh(doc)

    stored = db.get(Document, doc.id)
    assert stored.title == "Round trip"
    assert stored.content_html == "<p>hello</p>"
    assert stored.owner.email == "alice@example.com"

    share = DocumentShare(
        document_id=stored.id,
        user_id=db.scalar(select(User).where(User.email == "bob@example.com")).id,
        permission=SharePermission.edit,
    )
    db.add(share)
    db.commit()
    db.refresh(stored)

    assert len(stored.shares) == 1
    assert stored.shares[0].user.email == "bob@example.com"
    assert stored.shares[0].permission == SharePermission.edit

    db.delete(stored)
    db.commit()
    assert db.scalar(select(DocumentShare).where(DocumentShare.document_id == stored.id)) is None
