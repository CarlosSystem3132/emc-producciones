"""Modelos de la aplicación. El orden de importación define el orden de creación."""

from __future__ import annotations

from app.models.chat import ChatMessage, Conversation, FaqItem, LlmProvider
from app.models.commercial import (
    Activity,
    AssignmentHistory,
    Company,
    Contact,
    DuplicateCandidate,
    Import,
    ImportRow,
    Lead,
    LeadItem,
    Reservation,
    Rubro,
    SuppressionList,
)
from app.models.identity import (
    AuditLog,
    Event,
    ExecutiveProfile,
    OrganizationSettings,
    SenderAccount,
)
from app.models.inventory import Package, Stand, StandEvent, Zone
from app.models.messaging import (
    AutomationRun,
    Document,
    Layout,
    Notification,
    OutboundMessage,
    Template,
    TemplateVersion,
)
from app.models.user import RefreshToken, User

__all__ = [
    "Activity",
    "AssignmentHistory",
    "AuditLog",
    "AutomationRun",
    "ChatMessage",
    "Company",
    "Contact",
    "Conversation",
    "Document",
    "DuplicateCandidate",
    "Event",
    "ExecutiveProfile",
    "FaqItem",
    "Import",
    "ImportRow",
    "Layout",
    "Lead",
    "LeadItem",
    "LlmProvider",
    "Notification",
    "OrganizationSettings",
    "OutboundMessage",
    "Package",
    "RefreshToken",
    "Reservation",
    "Rubro",
    "SenderAccount",
    "Stand",
    "StandEvent",
    "SuppressionList",
    "Template",
    "TemplateVersion",
    "User",
    "Zone",
]
