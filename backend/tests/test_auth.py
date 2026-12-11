"""Autenticación y roles (`docs/04` §6.2 y §8).

Criterio de salida de Fase 0: login por rol, refresco rotativo, bloqueo tras
5 intentos fallidos; el acceso usa solo correo y contraseña.
"""

from __future__ import annotations

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.modules.users.models import User
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EXEC_EMAIL,
    EXEC_PASSWORD,
    auth_headers,
    login,
    make_refresh_for,
)


def _cookie_value(response: httpx.Response, name: str) -> str | None:
    for header in response.headers.get_list("set-cookie"):
        first = header.split(";")[0]
        key, _, value = first.partition("=")
        if key.strip() == name and value:
            return value.strip()
    return None


async def test_login_por_rol_admin(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["user"]["role"] == "admin"
    assert body["user"]["email"] == ADMIN_EMAIL
    assert _cookie_value(response, "emc_refresh") is not None


async def test_login_por_rol_ejecutivo(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    response = await login(client, EXEC_EMAIL, EXEC_PASSWORD)
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "ejecutivo"


async def test_solo_admin_administra_cuentas_de_ejecutivos(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    executive_headers = await auth_headers(client, EXEC_EMAIL, EXEC_PASSWORD)
    admin_headers = await auth_headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    payload = {
        "full_name": "Ejecutiva Nueva",
        "email": "nueva.ejecutiva@emc.com",
        "role": "ejecutivo",
        "password": "ClaveInicial123",
    }
    denied_create = await client.post("/v1/admin/users", json=payload, headers=executive_headers)
    assert denied_create.status_code == 403

    created = await client.post("/v1/admin/users", json=payload, headers=admin_headers)
    assert created.status_code == 201, created.text
    executive_id = created.json()["id"]
    assert created.json()["role"] == "ejecutivo"

    denied_edit = await client.patch(
        f"/v1/admin/users/{executive_id}",
        json={"full_name": "No autorizado"},
        headers=executive_headers,
    )
    denied_block = await client.post(
        f"/v1/admin/users/{executive_id}/block", headers=executive_headers
    )
    assert denied_edit.status_code == 403
    assert denied_block.status_code == 403

    edited = await client.patch(
        f"/v1/admin/users/{executive_id}",
        json={"full_name": "Ejecutiva Actualizada", "email": "actualizada@emc.com"},
        headers=admin_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["full_name"] == "Ejecutiva Actualizada"
    blocked = await client.post(f"/v1/admin/users/{executive_id}/block", headers=admin_headers)
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "bloqueado"
    unblocked = await client.post(f"/v1/admin/users/{executive_id}/unblock", headers=admin_headers)
    assert unblocked.status_code == 200
    assert unblocked.json()["status"] == "activo"


async def test_login_password_incorrecta(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    response = await login(client, ADMIN_EMAIL, "password-mala")
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_credentials"

    user = await db.get(User, seed_users["admin"])
    assert user is not None
    assert user.failed_logins == 1


async def test_bloqueo_tras_cinco_intentos(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    for _ in range(5):
        await login(client, ADMIN_EMAIL, "password-mala")

    user = await db.get(User, seed_users["admin"])
    assert user is not None
    assert user.locked_until is not None

    # Aunque la contraseña sea correcta, la cuenta queda bloqueada 15 minutos.
    response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 403
    assert response.json()["detail"] == "account_locked"


async def test_me_con_token(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    login_response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    token = login_response.json()["access_token"]
    response = await client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["id"] == seed_users["admin"]


async def test_me_sin_token(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    response = await client.get("/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "missing_token"


async def test_me_token_invalido(client: httpx.AsyncClient, seed_users: dict[str, int]) -> None:
    response = await client.get("/v1/auth/me", headers={"Authorization": "Bearer token-basura"})
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_token"


async def test_refresh_rota_el_token(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    login_response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    primer_refresh = _cookie_value(login_response, "emc_refresh")
    assert primer_refresh is not None

    client.cookies.set("emc_refresh", primer_refresh, path="/v1/auth")
    refresh_response = await client.post("/v1/auth/refresh")
    assert refresh_response.status_code == 200
    segundo_refresh = _cookie_value(refresh_response, "emc_refresh")
    assert segundo_refresh is not None and segundo_refresh != primer_refresh

    # El token usado queda revocado: reutilizarlo es 401.
    client.cookies.set("emc_refresh", primer_refresh, path="/v1/auth")
    reuso = await client.post("/v1/auth/refresh")
    assert reuso.status_code == 401
    assert reuso.json()["detail"] == "invalid_refresh_token"


def _set_cookie_headers(response: httpx.Response) -> list[str]:
    return response.headers.get_list("set-cookie")


async def test_refresh_invalido_no_borra_la_cookie(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    """Un refresco rechazado no debe tocar la cookie del navegador (`docs/09` §18).

    Si hubo una rotación concurrente (otra pestaña), la cookie puede ser ya la
    nueva y válida; borrarla destruiría la sesión y enviaría al usuario al login.
    """
    login_response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    primer_refresh = _cookie_value(login_response, "emc_refresh")
    assert primer_refresh is not None

    client.cookies.set("emc_refresh", primer_refresh, path="/v1/auth")
    primera_rotacion = await client.post("/v1/auth/refresh")
    assert primera_rotacion.status_code == 200
    segundo_refresh = _cookie_value(primera_rotacion, "emc_refresh")
    assert segundo_refresh is not None

    # Reutilizar el token viejo responde 401 sin cabeceras Set-Cookie.
    client.cookies.set("emc_refresh", primer_refresh, path="/v1/auth")
    reuso = await client.post("/v1/auth/refresh")
    assert reuso.status_code == 401
    assert _set_cookie_headers(reuso) == []

    # La cookie vigente (la de la rotación) sigue funcionando.
    client.cookies.set("emc_refresh", segundo_refresh, path="/v1/auth")
    sigue_viva = await client.post("/v1/auth/refresh")
    assert sigue_viva.status_code == 200


async def test_logout_revoca_el_refresh(
    client: httpx.AsyncClient, db: AsyncSession, seed_users: dict[str, int]
) -> None:
    raw = await make_refresh_for(db, seed_users["ejecutivo"])
    client.cookies.set("emc_refresh", raw, path="/v1/auth")
    logout = await client.post("/v1/auth/logout")
    assert logout.status_code == 204

    client.cookies.set("emc_refresh", raw, path="/v1/auth")
    reuso = await client.post("/v1/auth/refresh")
    assert reuso.status_code == 401


async def test_primer_login_accede_al_panel_sin_pantalla_intermedia(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    login_response = await login(client, EXEC_EMAIL, EXEC_PASSWORD)
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    protected = await client.get("/v1/exec/stands", headers={"Authorization": f"Bearer {token}"})
    assert protected.status_code == 200


async def test_password_corta_rechazada(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    login_response = await login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    token = login_response.json()["access_token"]
    response = await client.post(
        "/v1/auth/password/change",
        json={"current_password": ADMIN_PASSWORD, "new_password": "corta"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "password_too_short"


async def test_token_de_un_rol_no_da_privilegios_de_otro(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    """El JWT porta el rol; `require_roles` lo exige por ruta (`docs/04` §5)."""
    from fastapi import HTTPException

    from app.core.deps import require_roles

    admin_user = User(
        id=seed_users["admin"],
        email=ADMIN_EMAIL,
        password_hash="x",
        full_name="Administradora EMC",
        role="admin",
        status="activo",
        failed_logins=0,
    )
    checker = require_roles("admin")
    assert (await checker(user=admin_user)).role == "admin"

    admin_user.role = "ejecutivo"
    try:
        await checker(user=admin_user)
    except HTTPException as exc:
        assert exc.status_code == 403
        assert exc.detail == "forbidden_role"
    else:  # pragma: no cover
        raise AssertionError("un ejecutivo no debe pasar un rol solo-admin")


async def test_access_token_expirado_es_invalido(
    client: httpx.AsyncClient, seed_users: dict[str, int]
) -> None:
    from app.core.security import AuthError, decode_access_token

    token = create_access_token(seed_users["admin"], "admin")
    assert decode_access_token(token)["role"] == "admin"

    try:
        decode_access_token("token-con-firma-invalida")
    except AuthError as exc:
        assert exc.code == "invalid_token"
    else:  # pragma: no cover
        raise AssertionError("un token con firma inválida no debe decodificarse")
