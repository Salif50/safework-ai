"""Safety rules and custom safety profiles CRUD routes."""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.config import BUILTIN_PROFILES, DEFAULT_RULES, db_transaction
from backend.app.database import SafetyProfile, Setting, now
from backend.app.schemas import ProfilePayload, Rules

router = APIRouter(tags=["safety-rules"])


@router.get("/safety-rules/profiles")
def profiles():
    builtin = {
        key: {
            **DEFAULT_RULES,
            "required": item["required"],
            "label": item["name"],
            "description": item["description"],
            "builtin": True,
        }
        for key, item in BUILTIN_PROFILES.items()
    }
    with db_transaction() as db:
        custom_rows = db.scalars(
            select(SafetyProfile).order_by(SafetyProfile.created_at.asc())
        ).all()
    for row in custom_rows:
        builtin[str(row.id)] = {
            **DEFAULT_RULES,
            **row.config,
            "id": str(row.id),
            "label": row.name,
            "description": row.description,
            "builtin": False,
        }
    return builtin


@router.post("/safety-rules/profiles", status_code=201)
def create_profile(payload: ProfilePayload):
    config = payload.config.model_dump()
    config["required"] = list(dict.fromkeys(config["required"]))
    profile = SafetyProfile(
        id=uuid4(),
        name=payload.name.strip(),
        description=payload.description.strip(),
        config=config,
    )
    try:
        with db_transaction() as db:
            db.add(profile)
    except IntegrityError:
        raise HTTPException(409, "Un profil portant ce nom existe déjà.") from None
    return jsonable_encoder(profile)


@router.patch("/safety-rules/profiles/{profile_id}")
def update_profile(profile_id: UUID, payload: ProfilePayload):
    config = payload.config.model_dump()
    config["required"] = list(dict.fromkeys(config["required"]))
    try:
        with db_transaction() as db:
            record = db.get(SafetyProfile, profile_id, with_for_update=True)
            if record is None:
                raise HTTPException(404, "Profil introuvable.")
            record.name = payload.name.strip()
            record.description = payload.description.strip()
            record.config = config
            record.updated_at = now()
            return jsonable_encoder(record)
    except IntegrityError:
        raise HTTPException(409, "Un profil portant ce nom existe déjà.") from None


@router.delete("/safety-rules/profiles/{profile_id}", status_code=204)
def delete_profile(profile_id: UUID):
    with db_transaction() as db:
        record = db.get(SafetyProfile, profile_id, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Profil introuvable.")
        db.delete(record)


@router.get("/safety-rules")
def get_rules():
    with db_transaction() as db:
        record = db.get(Setting, "rules")
        return {**DEFAULT_RULES, **(record.value if record else {})}


@router.patch("/safety-rules")
def save_rules(data: Rules):
    value = data.model_dump()
    value["required"] = list(dict.fromkeys(value["required"]))
    with db_transaction() as db:
        db.merge(Setting(key="rules", value=value))
    return value
