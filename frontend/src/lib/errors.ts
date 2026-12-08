/**
 * Traducción centralizada de los códigos estables de error de la API
 * (`application/problem+json`, `detail` = código estable) a mensajes claros en
 * español con la acción sugerida (`docs/03` §0.6). Nunca se muestran errores
 * técnicos al usuario.
 */

export interface ProblemTranslation {
  /** Mensaje claro, sin tecnicismos. */
  message: string;
  /** Acción sugerida para el usuario. */
  action: string;
}

const FALLBACK: ProblemTranslation = {
  message: 'Ocurrió un problema inesperado al comunicarse con el sistema.',
  action: 'Inténtalo de nuevo en unos segundos; si persiste, contacta al administrador.',
};

/** Códigos principales (campo `detail` de problem+json). */
const MESSAGES: Record<string, ProblemTranslation> = {
  // Autenticación (docs/03 §2)
  invalid_credentials: {
    message: 'El correo o la contraseña no son correctos.',
    action: 'Revisa los datos e inténtalo de nuevo.',
  },
  account_locked: {
    message: 'La cuenta está bloqueada temporalmente por intentos fallidos.',
    action: 'Espera 15 minutos y vuelve a intentar, o contacta al administrador.',
  },
  account_blocked: {
    message: 'La cuenta está bloqueada.',
    action: 'Contacta al administrador para reactivarla.',
  },
  account_inactive: {
    message: 'La cuenta está desactivada.',
    action: 'Contacta al administrador.',
  },
  invalid_token: {
    message: 'Tu sesión ya no es válida.',
    action: 'Vuelve a iniciar sesión.',
  },
  missing_token: {
    message: 'Falta la autenticación de la sesión.',
    action: 'Vuelve a iniciar sesión.',
  },
  missing_refresh_token: {
    message: 'Tu sesión expiró.',
    action: 'Vuelve a iniciar sesión.',
  },
  invalid_refresh_token: {
    message: 'Tu sesión expiró.',
    action: 'Vuelve a iniciar sesión.',
  },
  forbidden_role: {
    message: 'Tu rol no tiene permiso para esta acción.',
    action: 'Si necesitas acceso, solicítalo al administrador.',
  },
  password_too_short: {
    message: 'La contraseña es demasiado corta.',
    action: 'Usa al menos 8 caracteres.',
  },
  password_too_long: {
    message: 'La contraseña es demasiado larga.',
    action: 'Usa menos de 128 caracteres.',
  },

  // Dominio
  not_found: {
    message: 'El registro solicitado ya no existe.',
    action: 'Actualiza la lista y vuelve a intentarlo.',
  },
  conflict: {
    message: 'La operación entra en conflicto con el estado actual del registro.',
    action: 'Actualiza la información e inténtalo de nuevo.',
  },
  validation_error: {
    message: 'Hay datos inválidos o incompletos.',
    action: 'Revisa los campos marcados e inténtalo de nuevo.',
  },
  invalid_transition: {
    message: 'Ese cambio de estado no está permitido.',
    action: 'Revisa el estado actual del stand y elige una transición válida.',
  },
  invalid_stage: {
    message: 'Ese cambio de etapa no está permitido.',
    action: 'Elige una etapa válida dentro del flujo de seguimiento.',
  },
  discount_over_cap: {
    message: 'El descuento supera tu tope permitido.',
    action: 'Reduce el descuento o pide al administrador que lo aplique.',
  },
  no_candidates: {
    message: 'No hay ejecutivos disponibles para recibir la asignación.',
    action: 'Intenta más tarde o reasigna manualmente.',
  },
  already_processed: {
    message: 'Este registro ya fue procesado.',
    action: 'Actualiza la vista para ver el estado actual.',
  },
  has_active_reservation: {
    message: 'La empresa tiene una reserva activa.',
    action: 'Libera o confirma la reserva antes de continuar.',
  },
  stand_not_available: {
    message: 'El stand ya no está disponible.',
    action: 'Vuelve al plano y elige otro stand.',
  },
  company_has_sales: {
    message: 'El registro tiene ventas asociadas.',
    action: 'Desactívalo en lugar de eliminarlo.',
  },
  unknown_key: {
    message: 'La configuración solicitada no existe.',
    action: 'Verifica el nombre de la sección.',
  },
  storage_not_configured: {
    message: 'El almacenamiento de archivos no está configurado (docs/08).',
    action: 'Usa la referencia en texto o configura R2 (S3_ENDPOINT, S3_BUCKET, S3_KEY, S3_SECRET).',
  },
  file_too_large: {
    message: 'El archivo supera el máximo de 10 MB.',
    action: 'Reduce el tamaño o sube un archivo más liviano.',
  },
  unsupported_file: {
    message: 'El tipo de archivo no está permitido.',
    action: 'Sube un PDF o una imagen (JPG, PNG o WebP); los contratos solo en PDF.',
  },
  empty_import_file: {
    message: 'El archivo está vacío.',
    action: 'Revisa que tenga encabezados y al menos una fila.',
  },
  suppressed: {
    message: 'El destino está en la lista de exclusión.',
    action: 'Usa otro contacto o revisa la lista de exclusión.',
  },
  database_unavailable: {
    message: 'El servicio no está disponible en este momento.',
    action: 'Inténtalo de nuevo en unos minutos.',
  },

  // Sitio público
  rate_limited: {
    message: 'Demasiados intentos, vuelve a intentar en unos minutos.',
    action: 'Espera unos minutos antes de reenviar.',
  },
  turnstile_required: {
    message: 'Debes completar la verificación de seguridad.',
    action: 'Recarga la página e inténtalo de nuevo.',
  },
  network_error: {
    message: 'No se pudo conectar con el servidor.',
    action: 'Revisa tu conexión a internet e inténtalo de nuevo.',
  },

  // Documentos y plantillas (docs/03 §3.6-§3.7, docs/07 §6)
  template_not_published: {
    message: 'La plantilla aún no está publicada.',
    action: 'Elige una plantilla publicada o pide al administrador que la publique.',
  },
  template_incomplete: {
    message: 'La plantilla está incompleta.',
    action: 'Completa el contenido de la plantilla antes de continuar.',
  },
  block_locked: {
    message: 'Ese bloque está bloqueado y no se puede editar.',
    action: 'Edita solo los bloques desbloqueados.',
  },
  block_unknown: {
    message: 'El bloque indicado no existe en la plantilla.',
    action: 'Actualiza el editor y vuelve a intentarlo.',
  },
  template_syntax: {
    message: 'El texto usa sintaxis de plantilla no permitida.',
    action: 'Quita las marcas {% %} y usa solo las variables disponibles.',
  },
  variable_not_allowed: {
    message: 'El texto usa una variable que no está permitida.',
    action: 'Inserta solo variables de la lista disponible.',
  },
  missing_variable: {
    message: 'Faltan datos para una de las variables del texto.',
    action: 'Revisa las variables usadas y completa los datos faltantes.',
  },
  document_overflow: {
    message: 'El contenido no cabe en una sola hoja.',
    action: 'Acorta el texto del documento y vuelve a generarlo.',
  },
  do_not_contact: {
    message: 'La empresa está marcada como «No contactar».',
    action: 'Quita la marca «No contactar» si corresponde volver a escribirle.',
  },
};

/** Refinamientos por `reason` (extensión de problem+json). */
const REASON_MESSAGES: Record<string, Record<string, ProblemTranslation>> = {
  conflict: {
    stand_not_available: {
      message: 'Uno de los stands ya no está disponible.',
      action: 'Vuelve al plano y elige otro stand.',
    },
    stand_code_exists: {
      message: 'Ya existe un stand con ese código.',
      action: 'Usa un código diferente.',
    },
    zone_exists: {
      message: 'Ya existe una zona con ese nombre.',
      action: 'Usa un nombre diferente.',
    },
    rubro_exists: {
      message: 'Ya existe un rubro con ese nombre.',
      action: 'Usa un nombre diferente.',
    },
    not_reservado: {
      message: 'La reserva no está en estado «Reservado».',
      action: 'Actualiza la lista y revisa el estado actual.',
    },
    document_void: {
      message: 'El documento está anulado.',
      action: 'Genera un documento nuevo.',
    },
    document_not_generado: {
      message: 'El documento ya fue enviado y no se puede reenviar.',
      action: 'Genera un documento nuevo si necesitas enviarlo de nuevo.',
    },
    not_cancellable: {
      message: 'Este envío ya salió o ya fue cancelado.',
      action: 'Actualiza la cola de envíos.',
    },
  },
  validation_error: {
    amount_required: {
      message: 'Debes indicar el monto total de la venta.',
      action: 'Completa el monto y vuelve a confirmar.',
    },
    company_required: {
      message: 'Debes elegir o registrar la empresa.',
      action: 'Selecciona una empresa existente o registra una nueva.',
    },
    discard_reason_required: {
      message: 'Debes indicar el motivo del descarte.',
      action: 'Escribe el motivo y vuelve a intentarlo.',
    },
    discount_out_of_range: {
      message: 'El descuento indicado está fuera del rango permitido.',
      action: 'Ajusta el porcentaje de descuento.',
    },
    final_price_out_of_range: {
      message: 'El precio final está fuera del rango permitido.',
      action: 'Ajusta el precio final.',
    },
    invalid_executive: {
      message: 'El ejecutivo elegido no es válido o no está activo.',
      action: 'Elige un ejecutivo activo.',
    },
    not_an_executive: {
      message: 'El usuario seleccionado no es un ejecutivo.',
      action: 'Elige un usuario con rol de ejecutivo.',
    },
    non_positive_price: {
      message: 'El precio debe ser mayor que cero.',
      action: 'Corrige el precio e inténtalo de nuevo.',
    },
    package_not_available: {
      message: 'El paquete elegido no está disponible.',
      action: 'Elige otro paquete o el stand con paquete básico.',
    },
    proof_required: {
      message: 'Si registras un anticipo debes adjuntar el comprobante.',
      action: 'Adjunta el comprobante o deja el anticipo vacío.',
    },
    unknown_role: {
      message: 'El rol indicado no existe.',
      action: 'Elige «Administrador» o «Ejecutivo».',
    },
    unknown_seguimiento: {
      message: 'El filtro de seguimiento no es válido.',
      action: 'Elige una etapa de la lista.',
    },
    no_email: {
      message: 'El contacto no tiene correo registrado.',
      action: 'Agrega un correo al contacto y vuelve a intentarlo.',
    },
    lines_required: {
      message: 'Debes elegir al menos un stand para este documento.',
      action: 'Agrega una línea de stand y vuelve a intentarlo.',
    },
    too_many_lines: {
      message: 'El documento supera el máximo de stands permitidos.',
      action: 'Deja solo los stands necesarios (máximo 3).',
    },
    lead_company_mismatch: {
      message: 'La oportunidad no pertenece a la empresa elegida.',
      action: 'Elige una oportunidad de la misma empresa.',
    },
  },
  template_incomplete: {
    clause_empty: {
      message: 'El contrato tiene una cláusula vacía.',
      action: 'Completa todas las cláusulas antes de generar el contrato.',
    },
    subject_required: {
      message: 'A la plantilla de correo le falta el asunto.',
      action: 'Escribe el asunto y vuelve a publicar.',
    },
    no_versions: {
      message: 'La plantilla todavía no tiene contenido.',
      action: 'Crea una versión con el contenido de la plantilla.',
    },
  },
  invalid_transition: {
    package_not_applicable: {
      message: 'El paquete no aplica a este tipo de stand.',
      action: 'Elige un paquete que aplique al tipo de stand.',
    },
    use_specific_endpoint: {
      message: 'Este cambio debe hacerse desde la acción específica.',
      action: 'Usa «Confirmar venta», «Liberar stand» o «Cancelar venta».',
    },
    stand_not_available: {
      message: 'El stand ya no está disponible.',
      action: 'Vuelve al plano y elige otro stand.',
    },
  },
};

/** Devuelve el mensaje claro y la acción sugerida para un problema de la API. */
export function translateProblem(code: string, reason?: string): ProblemTranslation {
  if (reason) {
    const byReason = REASON_MESSAGES[code]?.[reason];
    if (byReason) return byReason;
  }
  return MESSAGES[code] ?? FALLBACK;
}

/** Códigos conocidos (para pruebas y documentación). */
export const PROBLEM_CODES: string[] = Object.keys(MESSAGES);
