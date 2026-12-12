"""Elimina la IA del chat: chat solo FAQ (`docs/01` §3, `docs/04` §7).

Los documentos corregidos excluyen cualquier agente de IA: el chat responde solo
desde `faq_items` y, sin coincidencia, con el mensaje de respaldo. En
consecuencia se elimina la tabla `llm_providers` (proveedores de IA) y las
columnas de `chat_messages` que registraban la llamada al modelo
(`provider`, `model`, `tokens`), que no forman parte del modelo de datos
documentado (`docs/04` §1.5).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Un despliegue anterior pudo guardar prompt/reglas/proveedores dentro de
    # chat.config. Con el esquema FAQ estricto, conserva solo campos vigentes y
    # completa valores predeterminados antes de que los lea la aplicación.
    op.execute(
        """
        UPDATE organization_settings
        SET value = jsonb_build_object(
            'limites', COALESCE(
                value->'limites',
                jsonb_build_object(
                    'max_caracteres', 500,
                    'mensajes_por_ip', 20,
                    'ventana_minutos', 10
                )
            ),
            'mensaje_sin_ia', COALESCE(
                value->'mensaje_sin_ia',
                '"En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará"'::jsonb
            )
        )
        WHERE key = 'chat.config'
        """
    )
    op.drop_table("llm_providers")
    op.drop_column("chat_messages", "tokens")
    op.drop_column("chat_messages", "model")
    op.drop_column("chat_messages", "provider")


def downgrade() -> None:
    op.add_column("chat_messages", sa.Column("provider", sa.String(length=30), nullable=True))
    op.add_column("chat_messages", sa.Column("model", sa.String(length=60), nullable=True))
    op.add_column("chat_messages", sa.Column("tokens", sa.Integer(), nullable=True))
    op.create_table(
        "llm_providers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("models", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=True),
        sa.Column("paused_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "name IN ('gemini', 'groq', 'openrouter')", name=op.f("ck_llm_providers_name")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_providers")),
        sa.UniqueConstraint("name", name=op.f("uq_llm_providers_name")),
    )
