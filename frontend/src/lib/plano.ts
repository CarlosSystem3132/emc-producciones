/**
 * Geometría fija del plano SVG del pabellón (52 stands, 36 interiores y 16
 * exteriores, 9 m² cada uno). Es la misma tabla de posiciones del diseño
 * original del sitio público: aquí se comparte para que el plano del sitio y el
 * de los paneles pinten el mismo dibujo.
 *
 * La posición se asigna por orden: el stand n-ésimo devuelto por la API ocupa
 * la ranura n; si el stand trae `map_ref` con un número de ranura (1–52), se
 * usa esa ranura.
 */

export interface PlanoSlot {
  slot: number;
  sector: string;
  x: number;
  y: number;
  tx: number;
  ty: number;
}

interface RawStand {
  id: number;
  sector: string;
  size: number;
  dim: string;
}

const RAW_STANDS: RawStand[] = [
  { id: 1, sector: 'Lateral Este · Sector Norte (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 2, sector: 'Lateral Este · Sector Norte (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 3, sector: 'Lateral Este · Sector Norte (Fila 3)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 4, sector: 'Acceso Norte · Zona Preferencial', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 5, sector: 'Acceso Norte · Zona Preferencial', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 6, sector: 'Lateral Oeste · Sector Norte (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 7, sector: 'Lateral Oeste · Sector Norte (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 8, sector: 'Lateral Oeste · Sector Norte (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 9, sector: 'Lateral Oeste · Sector Sur (Fila 1)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 10, sector: 'Lateral Oeste · Sector Sur (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 11, sector: 'Lateral Oeste · Sector Sur (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 12, sector: 'Acceso Sur Principal · Ala Oeste', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 13, sector: 'Acceso Sur Principal · Ala Este', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 14, sector: 'Lateral Este · Sector Sur (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 15, sector: 'Lateral Este · Sector Sur (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 16, sector: 'Lateral Este · Sector Sur (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 17, sector: 'Pabellón Central Sur · Col. Este (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 18, sector: 'Pabellón Central Sur · Col. Este (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 19, sector: 'Pabellón Central Sur · Col. Este (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 20, sector: 'Pabellón Central Sur · Col. Este (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 21, sector: 'Pabellón Central Sur · Col. Este (Fila 5)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 22, sector: 'Pabellón Central Norte · Col. Este (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 23, sector: 'Pabellón Central Norte · Col. Este (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 24, sector: 'Pabellón Central Norte · Col. Este (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 25, sector: 'Pabellón Central Norte · Col. Este (Fila 4)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 26, sector: 'Pabellón Central Sur · Columna 2 (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 27, sector: 'Pabellón Central Sur · Columna 2 (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 28, sector: 'Pabellón Central Sur · Columna 2 (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 29, sector: 'Pabellón Central Sur · Columna 2 (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 30, sector: 'Pabellón Central Sur · Columna 2 (Fila 5)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 31, sector: 'Pabellón Central Norte · Columna 2 (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 32, sector: 'Pabellón Central Norte · Columna 2 (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 33, sector: 'Pabellón Central Norte · Columna 2 (Fila 3)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 34, sector: 'Pabellón Central Norte · Columna 2 (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 35, sector: 'Pabellón Central Sur · Columna 3 (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 36, sector: 'Pabellón Central Sur · Columna 3 (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 37, sector: 'Pabellón Central Sur · Columna 3 (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 38, sector: 'Pabellón Central Sur · Columna 3 (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 39, sector: 'Pabellón Central Sur · Columna 3 (Fila 5)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 40, sector: 'Pabellón Central Norte · Columna 3 (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 41, sector: 'Pabellón Central Norte · Columna 3 (Fila 2)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 42, sector: 'Pabellón Central Norte · Columna 3 (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 43, sector: 'Pabellón Central Norte · Columna 3 (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 44, sector: 'Pabellón Central Sur · Col. Oeste (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 45, sector: 'Pabellón Central Sur · Col. Oeste (Fila 2)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 46, sector: 'Pabellón Central Sur · Col. Oeste (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 47, sector: 'Pabellón Central Sur · Col. Oeste (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 48, sector: 'Pabellón Central Sur · Col. Oeste (Fila 5)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 49, sector: 'Pabellón Central Norte · Col. Oeste (Fila 1)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 50, sector: 'Pabellón Central Norte · Col. Oeste (Fila 2)', size: 9, dim: '3 × 3 m', reserved: true },
  { id: 51, sector: 'Pabellón Central Norte · Col. Oeste (Fila 3)', size: 9, dim: '3 × 3 m', reserved: false },
  { id: 52, sector: 'Pabellón Central Norte · Col. Oeste (Fila 4)', size: 9, dim: '3 × 3 m', reserved: false },
];;

const RAW_COORDS: Record<number, { x: number; y: number; tx: number; ty: number }> = {
  1: { x: 434, y: 292, tx: 451, ty: 304 },
  2: { x: 434, y: 264, tx: 451, ty: 276 },
  3: { x: 434, y: 236, tx: 451, ty: 248 },
  4: { x: 343, y: 168, tx: 360, ty: 180 },
  5: { x: 304, y: 168, tx: 321, ty: 180 },
  6: { x: 212, y: 236, tx: 229, ty: 248 },
  7: { x: 212, y: 264, tx: 229, ty: 276 },
  8: { x: 212, y: 292, tx: 229, ty: 304 },
  9: { x: 212, y: 372, tx: 229, ty: 384 },
  10: { x: 212, y: 400, tx: 229, ty: 412 },
  11: { x: 212, y: 428, tx: 229, ty: 440 },
  12: { x: 304, y: 496, tx: 321, ty: 508 },
  13: { x: 343, y: 496, tx: 360, ty: 508 },
  14: { x: 434, y: 428, tx: 451, ty: 440 },
  15: { x: 434, y: 400, tx: 451, ty: 412 },
  16: { x: 434, y: 372, tx: 451, ty: 384 },
  17: { x: 382, y: 456, tx: 399, ty: 468 },
  18: { x: 382, y: 428, tx: 399, ty: 440 },
  19: { x: 382, y: 400, tx: 399, ty: 412 },
  20: { x: 382, y: 372, tx: 399, ty: 384 },
  21: { x: 382, y: 344, tx: 399, ty: 356 },
  22: { x: 382, y: 292, tx: 399, ty: 304 },
  23: { x: 382, y: 264, tx: 399, ty: 276 },
  24: { x: 382, y: 236, tx: 399, ty: 248 },
  25: { x: 382, y: 208, tx: 399, ty: 220 },
  26: { x: 343, y: 456, tx: 360, ty: 468 },
  27: { x: 343, y: 428, tx: 360, ty: 440 },
  28: { x: 343, y: 400, tx: 360, ty: 412 },
  29: { x: 343, y: 372, tx: 360, ty: 384 },
  30: { x: 343, y: 344, tx: 360, ty: 356 },
  31: { x: 343, y: 292, tx: 360, ty: 304 },
  32: { x: 343, y: 264, tx: 360, ty: 276 },
  33: { x: 343, y: 236, tx: 360, ty: 248 },
  34: { x: 343, y: 208, tx: 360, ty: 220 },
  35: { x: 304, y: 456, tx: 321, ty: 468 },
  36: { x: 304, y: 428, tx: 321, ty: 440 },
  37: { x: 304, y: 400, tx: 321, ty: 412 },
  38: { x: 304, y: 372, tx: 321, ty: 384 },
  39: { x: 304, y: 344, tx: 321, ty: 356 },
  40: { x: 304, y: 292, tx: 321, ty: 304 },
  41: { x: 304, y: 264, tx: 321, ty: 276 },
  42: { x: 304, y: 236, tx: 321, ty: 248 },
  43: { x: 304, y: 208, tx: 321, ty: 220 },
  44: { x: 265, y: 456, tx: 282, ty: 468 },
  45: { x: 265, y: 428, tx: 282, ty: 440 },
  46: { x: 265, y: 400, tx: 282, ty: 412 },
  47: { x: 265, y: 372, tx: 282, ty: 384 },
  48: { x: 265, y: 344, tx: 282, ty: 356 },
  49: { x: 265, y: 292, tx: 282, ty: 304 },
  50: { x: 265, y: 264, tx: 282, ty: 276 },
  51: { x: 265, y: 236, tx: 282, ty: 248 },
  52: { x: 265, y: 208, tx: 282, ty: 220 },
};;

/** 52 ranuras del plano, ordenadas por número de stand. */
export const PLANO_SLOTS: PlanoSlot[] = RAW_STANDS.map((stand) => ({
  slot: stand.id,
  sector: stand.sector,
  ...(RAW_COORDS[stand.id] ?? { x: 0, y: 0, tx: 0, ty: 0 }),
}));

/** Dimensiones fijas del stand en el plano (3 × 3 m → 9 m²). */
export const PLANO_STAND_DIM = '3 × 3 m';

/**
 * Asocia cada registro de la API a una ranura del plano. Prioriza el número de
 * ranura que indique `map_ref` (campo libre del stand) y, si no, reparte por
 * orden de llegada.
 */
export function mapStandsToSlots<T extends { id: number; map_ref?: string | null }>(
  stands: T[],
): Map<number, T> {
  const bySlot = new Map<number, T>();
  const pending: T[] = [];
  for (const stand of stands) {
    const match = /([0-9]{1,2})s*$/.exec(stand.map_ref ?? '');
    const slot = match ? Number.parseInt(match[1], 10) : NaN;
    if (Number.isInteger(slot) && slot >= 1 && slot <= PLANO_SLOTS.length && !bySlot.has(slot)) {
      bySlot.set(slot, stand);
    } else {
      pending.push(stand);
    }
  }
  let next = 1;
  for (const stand of pending) {
    while (next <= PLANO_SLOTS.length && bySlot.has(next)) next += 1;
    if (next > PLANO_SLOTS.length) break;
    bySlot.set(next, stand);
  }
  return bySlot;
}
