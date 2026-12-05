"""Modelo ORM del módulo `faq`: Preguntas frecuentes del chat (docs/04 §1.5)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class FaqItem(Base):
    __tablename__ = "faq_items"
    __table_args__ = (Index("ix_faq_items_search", "search", postgresql_using="gin"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    keywords: Mapped[list[Any] | None] = mapped_column(JSONB)
    language: Mapped[str] = mapped_column(String(5), nullable=False, default="es")
    active: Mapped[bool] = mapped_column(default=True)
    search: Mapped[str | None] = mapped_column(TSVECTOR)
