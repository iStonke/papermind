import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class PasskeyConfigResponse(BaseModel):
    """Public: where passkeys work and whether offering them makes sense."""

    origin: str | None = None
    in_use: bool = False


class PasskeyOptionsResponse(BaseModel):
    challenge_id: uuid.UUID
    public_key: dict[str, Any]


class PasskeyRegisterOptionsRequest(BaseModel):
    """The current password re-confirms who is adding a new way to sign in."""

    password: str = Field(min_length=1, max_length=1024)


class PasskeyLoginRequest(BaseModel):
    challenge_id: uuid.UUID
    credential: dict[str, Any]


def _clean_name(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("Name must not be empty")
    return cleaned


class PasskeyRegisterRequest(PasskeyLoginRequest):
    name: str = Field(min_length=1, max_length=80)

    _name = field_validator("name")(_clean_name)


class PasskeyRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)

    _name = field_validator("name")(_clean_name)


class PasskeyRead(ORMModel):
    id: uuid.UUID
    name: str
    backed_up: bool
    created_at: datetime
    last_used_at: datetime | None = None
