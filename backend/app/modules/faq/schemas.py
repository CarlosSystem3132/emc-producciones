"""Esquemas del módulo `faq` (`docs/03` §3.10, `docs/04` §6.3)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.faq.models import FaqItem


class FaqBase(BaseModel):
    """Campos editables de una pregunta frecuente."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=2, max_length=300)
    answer: str = Field(min_length=1, max_length=4000)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    language: str = Field(default="es", min_length=2, max_length=5)
    active: bool = True

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, value: list[str]) -> list[str]:
        seen: list[str] = []
        for raw in value:
            word = raw.strip().lower()
            if word and word not in seen:
                seen.append(word)
        return seen


class FaqCreate(FaqBase):
    pass


class FaqPatch(BaseModel):
    """Edición parcial: solo llegan los campos enviados (`docs/03` §3.10 «Editar»)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str | None = Field(default=None, min_length=2, max_length=300)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    keywords: list[str] | None = Field(default=None, max_length=20)
    language: str | None = Field(default=None, min_length=2, max_length=5)
    active: bool | None = None

    @field_validator("keywords")
    @classmethod
    def _clean_keywords(cls, value: list[str] | None) -> list[str] | None:
        return FaqBase._clean_keywords(value) if value is not None else None


class FaqTestIn(BaseModel):
    """Pregunta de prueba para el botón «Probar» (`docs/03` §3.10)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=2, max_length=300)


class FaqMatch(BaseModel):
    """Resultado de una búsqueda en preguntas frecuentes (AF-06, `docs/06`)."""

    model_config = ConfigDict(extra="ignore")

    id: int
    question: str
    answer: str
    rank: float


def faq_out(row: FaqItem) -> dict[str, Any]:
    return {
        "id": row.id,
        "question": row.question,
        "answer": row.answer,
        "keywords": list(row.keywords or []),
        "language": row.language,
        "active": row.active,
    }
