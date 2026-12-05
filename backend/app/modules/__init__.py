"""Módulos de la aplicación: corte vertical por dominio (`docs/02` §1.4).

Cada módulo reúne lo que pertenece a un dominio: `models.py` (ORM), `schemas.py`
(Pydantic), `repository.py` (acceso a datos), `service.py` (reglas) y `router.py`
(HTTP). `main.py` monta los routers con su prefijo de rol.

Este paquete importa todos los modelos para que `Base.metadata` esté completo,
que es lo que necesita Alembic. En el código de la aplicación se importa cada
modelo desde su módulo, no desde aquí.
"""

from app.modules.assignment import models as _assignment_models  # noqa: F401
from app.modules.audit import models as _audit_models  # noqa: F401
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.chat import models as _chat_models  # noqa: F401
from app.modules.companies import models as _companies_models  # noqa: F401
from app.modules.documents import models as _documents_models  # noqa: F401
from app.modules.duplicates import models as _duplicates_models  # noqa: F401
from app.modules.faq import models as _faq_models  # noqa: F401
from app.modules.imports import models as _imports_models  # noqa: F401
from app.modules.internal import models as _internal_models  # noqa: F401
from app.modules.leads import models as _leads_models  # noqa: F401
from app.modules.llm_router import models as _llm_router_models  # noqa: F401
from app.modules.notifications import models as _notifications_models  # noqa: F401
from app.modules.outbound import models as _outbound_models  # noqa: F401
from app.modules.packages import models as _packages_models  # noqa: F401
from app.modules.reservations import models as _reservations_models  # noqa: F401
from app.modules.settings import models as _settings_models  # noqa: F401
from app.modules.stands import models as _stands_models  # noqa: F401
from app.modules.templates import models as _templates_models  # noqa: F401
from app.modules.users import models as _users_models  # noqa: F401
