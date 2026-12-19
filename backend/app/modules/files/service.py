"""Archivos adjuntos en R2/S3 (`docs/08`): comprobantes, contratos, foto y logo.

La API media en la carga para validar tipo y tamaño y para no exponer las
credenciales de R2 al navegador (`docs/08` §5: `S3_ENDPOINT`, `S3_BUCKET`,
`S3_KEY`, `S3_SECRET`). El objeto se guarda bajo una llave con el propósito como
prefijo (`comprobante/…`, `contrato/…`, `avatar/…`, `logo/…`) y el panel usa una
URL firmada de lectura. Sin configuración de almacenamiento responde
`storage_not_configured` y el panel ofrece la referencia en texto.

Límites de `docs/03` §3.5.1 y §4.3: PDF o imagen, máximo 10 MB; el contrato
firmado es PDF.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, cast

from app.core.config import get_settings
from app.core.errors import ProblemError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

PURPOSES = ("comprobante", "contrato", "avatar", "logo")

#: Extensiones permitidas por propósito (`docs/03` §3.5.1, §4.3 y §4.5).
_EXT_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
_PDF_ONLY = ("contrato",)
_SAFE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")

PRESIGNED_EXPIRES = 3600


def storage_configured() -> bool:
    settings = get_settings()
    return bool(settings.s3_endpoint and settings.s3_bucket and settings.s3_key and settings.s3_secret)


def _require_configured() -> None:
    if not storage_configured():
        raise ProblemError(503, "storage_not_configured")


def _client() -> Any:
    """Cliente S3 contra el endpoint de R2 (`docs/08`); importación diferida."""
    import boto3

    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_key,
        aws_secret_access_key=settings.s3_secret,
    )


def _check_filename(purpose: str, filename: str) -> str:
    if purpose not in PURPOSES:
        raise ProblemError(422, "validation_error", reason="unknown_purpose")
    lowered = filename.lower()
    extension = ""
    for candidate in _EXT_TYPES:
        if lowered.endswith(candidate):
            extension = candidate
            break
    if not extension:
        raise ProblemError(422, "unsupported_file")
    if purpose in _PDF_ONLY and extension != ".pdf":
        raise ProblemError(422, "unsupported_file")
    return extension


def build_key(purpose: str, filename: str) -> tuple[str, str]:
    """Devuelve (key, content_type) con un nombre de archivo seguro y único."""
    extension = _check_filename(purpose, filename)
    safe = _SAFE_NAME.sub("-", filename.rsplit("/", 1)[-1])[-80:] or f"archivo{extension}"
    return f"{purpose}/{uuid.uuid4().hex[:12]}-{safe}", _EXT_TYPES[extension]


def validate_key(key: str) -> str:
    """Solo llaves de los prefijos de propósito: nada de lecturas arbitrarias."""
    if not isinstance(key, str) or "/" not in key:
        raise ProblemError(422, "validation_error", reason="invalid_file_key")
    prefix = key.split("/", 1)[0]
    if prefix not in PURPOSES or ".." in key:
        raise ProblemError(422, "validation_error", reason="invalid_file_key")
    return key


def upload(purpose: str, filename: str, data: bytes) -> dict[str, Any]:
    """Sube el archivo a R2 y devuelve su llave y URL firmada de lectura."""
    _require_configured()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ProblemError(422, "file_too_large")
    if not data:
        raise ProblemError(422, "unsupported_file")
    key, content_type = build_key(purpose, filename)
    _client().put_object(
        Bucket=get_settings().s3_bucket,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    return {"key": key, "url": presigned_url(key), "content_type": content_type}


def presigned_url(key: str) -> str:
    """URL firmada de lectura (1 hora) para vista previa y descarga."""
    _require_configured()
    validate_key(key)
    return cast(
        str,
        _client().generate_presigned_url(
            "get_object",
            Params={"Bucket": get_settings().s3_bucket, "Key": key},
            ExpiresIn=PRESIGNED_EXPIRES,
        ),
    )


def fetch_bytes(key: str) -> bytes:
    """Descarga un objeto (lo usa el render del logo, `docs/03` §3.6)."""
    _require_configured()
    validate_key(key)
    response = _client().get_object(Bucket=get_settings().s3_bucket, Key=key)
    return bytes(response["Body"].read())
