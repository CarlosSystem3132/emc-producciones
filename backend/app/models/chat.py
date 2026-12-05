"""Chat y preguntas frecuentes (`docs/04` §1.5).

Tablas de la migración de ajuste; el chat con IA es la Fase 4.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("status IN ('abierta', 'derivada', 'cerrada')", name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    lead_id: Mapped[int | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    intent: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="abierta")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('usuario', 'asistente', 'sistema')", name="role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(30))
    model: Mapped[str | None] = mapped_column(String(60))
    tokens: Mapped[int | None] = mapped_column(Integer)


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


class LlmProvider(Base):
    __tablename__ = "llm_providers"
    __table_args__ = (CheckConstraint("name IN ('gemini', 'groq', 'openrouter')", name="name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(default=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    models: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB)
    status: Mapped[str | None] = mapped_column(String(20))
    paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
