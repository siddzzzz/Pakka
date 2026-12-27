from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.db import Contact, Note, get_db
from backend.services.assistant_actions import serialize_contact, upsert_contact

router = APIRouter(prefix="/api", tags=["notes-contacts"])


@router.get("/notes")
def list_notes(db: Session = Depends(get_db)):
    rows = db.query(Note).order_by(Note.created_at.desc()).limit(50).all()
    return {
        "notes": [
            {
                "id": n.id,
                "title": n.title,
                "content": n.content,
                "category": n.category,
                "created_at": n.created_at,
            }
            for n in rows
        ]
    }


@router.delete("/notes/{note_id}")
def delete_note(note_id: str, db: Session = Depends(get_db)):
    row = db.query(Note).filter(Note.id == note_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": note_id}


@router.get("/contacts")
def list_contacts(db: Session = Depends(get_db)):
    rows = db.query(Contact).order_by(Contact.name.asc()).all()
    return {"contacts": [serialize_contact(c) for c in rows]}


@router.post("/contacts")
def save_contact(payload: Dict[str, Any], db: Session = Depends(get_db)):
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="name is required")
    row = upsert_contact(
        db=db,
        name=name,
        phone=str(payload.get("phone") or "").strip() or None,
        email=str(payload.get("email") or "").strip() or None,
        relation=str(payload.get("relation") or "family").strip(),
        aliases=str(payload.get("aliases") or "").strip(),
    )
    return serialize_contact(row)


@router.delete("/contacts/{contact_id}")
def delete_contact(contact_id: str, db: Session = Depends(get_db)):
    row = db.query(Contact).filter(Contact.id == contact_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Contact not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": contact_id}
