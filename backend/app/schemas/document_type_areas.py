from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.schemas.common import ORMModel

AreaKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,63}$")]


class DocumentTypeAreaName(BaseModel):
    name: str = Field(min_length=2, max_length=60)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        name = " ".join(value.split())
        if len(name) < 2:
            raise ValueError("Der Bereich muss mindestens 2 Zeichen enthalten.")
        if name.casefold() == "ohne bereich":
            raise ValueError("Bitte einen eigenen Bereichsnamen verwenden.")
        return name


class DocumentTypeAreaRead(ORMModel):
    key: str
    name: str
    sort_order: int = 0
    usage_count: int = 0


class DocumentTypeAreaList(BaseModel):
    items: list[DocumentTypeAreaRead]


class DocumentTypeAreaDelete(BaseModel):
    replacement_key: AreaKey | None = None
