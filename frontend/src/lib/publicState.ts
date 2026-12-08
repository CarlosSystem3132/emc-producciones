/**
 * Estado compartido del sitio público: bandeja de selección de stands y apertura
 * del formulario flotante único (docs/03 §1.1–1.2).
 *
 * Vive en un módulo (no en React) para que el plano, los paquetes, el botón de
 * WhatsApp y el formulario se comuniquen sin importar en qué isla estén.
 */

import type { PublicPackage, PublicStand } from './types';

/**
 * Máximo de stands por solicitud (`docs/01` §4). El valor vigente lo define el
 * panel (`hold.max_stands`, `docs/03` §3.12) y lo publica `GET /v1/public/event`.
 */
export const DEFAULT_MAX_SELECTION = 3;
let maxSelection = DEFAULT_MAX_SELECTION;

export function getMaxSelection(): number {
  return maxSelection;
}

export function setMaxSelection(value: number | undefined): void {
  if (Number.isInteger(value) && (value as number) > 0) {
    maxSelection = value as number;
    emit();
  }
}

export interface SelectionItem {
  stand: PublicStand;
  /** `null` = «Stand con paquete básico». */
  packageId: number | null;
  packageName: string;
  currency: string;
  /** Precio referencial: el paquete reemplaza el precio del stand, nunca se suma. */
  price: number;
}

export const BASIC_PACKAGE_LABEL = 'Stand con paquete básico';

const listeners = new Set<() => void>();
let selection: SelectionItem[] = [];

function emit(): void {
  for (const listener of listeners) listener();
}

export function getSelection(): SelectionItem[] {
  return selection;
}

export function subscribeSelection(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function priceOf(stand: PublicStand, pack: PublicPackage | null): number {
  const standPrice = Number.parseFloat(stand.price) || 0;
  return pack ? Number.parseFloat(pack.price) || standPrice : standPrice;
}

/** Paquetes aplicables a un stand según su tipo (`applies_to`). */
export function packagesForStand(
  stand: PublicStand,
  packages: PublicPackage[],
): PublicPackage[] {
  return packages.filter((p) => p.applies_to === 'ambos' || p.applies_to === stand.type);
}

/** Añade un stand a la bandeja (sin duplicar y respetando el máximo). */
export function addStand(stand: PublicStand, pack: PublicPackage | null = null): boolean {
  if (selection.some((item) => item.stand.id === stand.id)) return true;
  if (selection.length >= getMaxSelection()) return false;
  selection = [
    ...selection,
    {
      stand,
      packageId: pack?.id ?? null,
      packageName: pack?.name ?? BASIC_PACKAGE_LABEL,
      currency: pack?.currency ?? stand.currency,
      price: priceOf(stand, pack),
    },
  ];
  emit();
  return true;
}

export function removeStand(standId: number): void {
  selection = selection.filter((item) => item.stand.id !== standId);
  emit();
}

export function clearSelection(): void {
  selection = [];
  emit();
}

/** Cambia la opción de compra de un stand seleccionado. */
export function setPurchaseOption(
  standId: number,
  pack: PublicPackage | null,
): void {
  selection = selection.map((item) =>
    item.stand.id === standId
      ? {
          ...item,
          packageId: pack ? pack.id : null,
          packageName: pack ? pack.name : BASIC_PACKAGE_LABEL,
          currency: pack ? pack.currency : item.stand.currency,
          price: priceOf(item.stand, pack),
        }
      : item,
  );
  emit();
}

/** Total referencial de la bandeja (el paquete reemplaza el precio del stand). */
export function selectionTotalsByCurrency(): Record<string, number> {
  return selection.reduce<Record<string, number>>((totals, item) => {
    totals[item.currency] = (totals[item.currency] ?? 0) + item.price;
    return totals;
  }, {});
}

/** Si un stand deja de estar disponible se avisa y se quita de la bandeja. */
export function dropIfUnavailable(standId: number): boolean {
  if (!selection.some((item) => item.stand.id === standId)) return false;
  removeStand(standId);
  return true;
}

// ------------------------------------------------------------ Formulario flotante

export const OPEN_REQUEST_FORM_EVENT = 'emc:open-request-form';

export interface OpenRequestFormDetail {
  /** Origen de la apertura (plano, whatsapp, paquetes…). */
  source?: string;
  /**
   * Conversación del chat que abre el formulario (AF-06): el lead debe
   * vincularse a ella (`docs/06` §2, AF-01 paso 5).
   */
  conversationId?: number;
}

/** Abre el formulario flotante único desde cualquier isla o botón del sitio. */
export function openRequestForm(detail: OpenRequestFormDetail = {}): void {
  window.dispatchEvent(new CustomEvent<OpenRequestFormDetail>(OPEN_REQUEST_FORM_EVENT, { detail }));
}

// --------------------------------------------------------- Refresco del plano

export const STANDS_REFRESH_EVENT = 'emc:refresh-stands';

export interface StandsRefreshDetail {
  /** Aviso que muestra el plano junto al refresco (por ejemplo tras un 409). */
  notice?: string;
}

/** Pide al plano público una actualización inmediata de la disponibilidad. */
export function refreshStands(notice?: string): void {
  window.dispatchEvent(new CustomEvent<StandsRefreshDetail>(STANDS_REFRESH_EVENT, { detail: { notice } }));
}
