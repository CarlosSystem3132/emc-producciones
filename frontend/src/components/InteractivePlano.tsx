import { useEffect, useState, useRef } from 'react';
import type { KeyboardEvent, MouseEvent } from 'react';
import { motion } from 'framer-motion';
import { STAND_COORDS } from '../lib/planoGeometry';
import ExpoArena from './ExpoArena';
import MapViewport from './MapViewport';
import { apiGet } from '../lib/api';
import { formatMoney, formatNumber } from '../lib/format';
import type { PublicEvent, PublicPackage, PublicStand } from '../lib/types';
import { addStand, dropIfUnavailable, getMaxSelection, getSelection, openRequestForm, packagesForStand, removeStand, selectionTotalsByCurrency, setMaxSelection, setPurchaseOption, STANDS_REFRESH_EVENT, subscribeSelection, type StandsRefreshDetail } from '../lib/publicState';

interface StandItem extends PublicStand {
  slot: number;
  size: number;
  reserved: boolean;
}

/** Etiqueta del estado público (`docs/03` §0): Disponible, Reservado o Vendido. */
function publicStatusLabel(status: string): string {
  if (status === 'vendido') return 'Vendido';
  return status === 'disponible' ? 'Disponible' : 'Reservado';
}

/** Clase visual: libre, reservado (bloqueo incluido) o vendido (rojo, §0). */
function standStateClass(status: string): string {
  if (status === 'vendido') return 'sold';
  return status === 'disponible' ? '' : 'reserved';
}




export default function InteractivePlano() {
  const [stands, setStands] = useState<StandItem[]>([]);
  const [packages, setPackages] = useState<PublicPackage[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedPackageId, setSelectedPackageId] = useState<number | null>(null);
  /** La ventana flotante del stand solo se abre al elegirlo (`docs/03` §0.2). */
  const [detailOpen, setDetailOpen] = useState(false);
  const [, setSelectionVersion] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const [filter, setFilter] = useState<'all' | 'disponibles' | 'reservados'>('all');
  const [zoneFilter, setZoneFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [notice, setNotice] = useState('');
  const [tooltip, setTooltip] = useState({ show: false, x: 0, y: 0, text: '' });
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    const update = async () => {
      try {
        const [result, packageResult] = await Promise.all([
          apiGet<{ items: PublicStand[] }>('/v1/public/stands'),
          apiGet<{ items: PublicPackage[] }>('/v1/public/packages'),
        ]);
        if (!active) return;
        const ordered = [...(result.items ?? [])].sort((a, b) => a.id - b.id);
        const mapped = ordered.map((stand, index): StandItem => ({
          ...stand,
          slot: (() => {
            const match = /([0-9]{1,2})s*$/.exec(stand.map_ref ?? '');
            const explicit = match ? Number(match[1]) : NaN;
            return Number.isInteger(explicit) && explicit >= 1 && explicit <= 52 ? explicit : index + 1;
          })(),

          size: Number(stand.area_m2),
          reserved: stand.status !== 'disponible',
        }));
        setStands(mapped);
        setPackages(packageResult.items ?? []);
        setSelectedId((current) => current ?? mapped[0]?.id ?? null);
        const chosen = new Set(getSelection().map((item) => item.stand.id));
        const lost = mapped.filter((item) => chosen.has(item.id) && item.status !== 'disponible');
        for (const item of mapped) if (item.status !== 'disponible') dropIfUnavailable(item.id);
        if (lost.length > 0) {
          // `docs/03` §1.1: se avisa y se quita de la selección.
          setNotice(`Este stand ya no está disponible y se quitó de su solicitud: ${lost.map((item) => item.code).join(', ')}.`);
        }
        setLoadError(false);
      } catch {
        if (active) setLoadError(true);
      }
    };
    const unsubscribe = subscribeSelection(() => setSelectionVersion((version) => version + 1));
    // `docs/03` §1.1–1.2: el máximo de stands por solicitud lo define el panel.
    void apiGet<PublicEvent>('/v1/public/event')
      .then((event) => {
        if (active) setMaxSelection(event.limits?.max_stands_per_request ?? 3);
      })
      .catch(() => {
        /* Sin configuración se conserva el máximo por defecto (3). */
      });
    // `docs/03` §1.1: refresco inmediato cuando otro componente lo pide (p. ej. un 409).
    const onRefresh = (event: Event) => {
      const detail = (event as CustomEvent<StandsRefreshDetail>).detail;
      if (detail?.notice) setNotice(detail.notice);
      void update();
    };
    window.addEventListener(STANDS_REFRESH_EVENT, onRefresh);
    void update();
    const timer = window.setInterval(update, 15_000);
    return () => {
      active = false;
      window.clearInterval(timer);
      unsubscribe();
      window.removeEventListener(STANDS_REFRESH_EVENT, onRefresh);
    };
  }, []);

  const availableCount = stands.filter((stand) => stand.status === 'disponible').length;
  const unavailableCount = stands.length - availableCount;
  const zones = [...new Set(stands.map((stand) => stand.zone))].sort();
  const types = [...new Set(stands.map((stand) => stand.type))].sort();
  const selectionCount = getSelection().length;
  const maxSelection = getMaxSelection();
  // Ventana flotante del stand (`docs/03` §1.1): muestra el stand elegido.
  const detailStand = stands.find((stand) => stand.id === selectedId) ?? null;
  const currentPackages = detailStand ? packagesForStand(detailStand, packages) : [];
  const selectedPackage = currentPackages.find((pack) => pack.id === selectedPackageId) ?? null;
  const estimatedPrice = detailStand
    ? Number(selectedPackage?.price ?? detailStand.price)
    : 0;

  const handleMapClick = (e: MouseEvent<HTMLDivElement>) => {
    const target = (e.target as HTMLElement).closest('.stand-node');
    if (target) {
      const id = parseInt(target.getAttribute('data-id') || '', 10);
      if (id) {
        setSelectedId(id);
        setSelectedPackageId(getSelection().find((item) => item.stand.id === id)?.packageId ?? null);
        setDetailOpen(true);
      }
    }
  };

  const handleStandKeyDown = (e: KeyboardEvent<SVGGElement>, id: number) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      setSelectedId(id);
      setSelectedPackageId(getSelection().find((item) => item.stand.id === id)?.packageId ?? null);
      setDetailOpen(true);
    }
  };

  const handleMouseMove = (e: MouseEvent<HTMLDivElement>) => {
    const target = (e.target as HTMLElement).closest('.stand-node');
    if (!target || !containerRef.current) {
      setTooltip((prev) => ({ ...prev, show: false }));
      return;
    }
    const id = parseInt(target.getAttribute('data-id') || '', 10);
    const stand = stands.find((s) => s.id === id);
    if (!stand) return;

    const rect = containerRef.current.getBoundingClientRect();
    const statusText = publicStatusLabel(stand.status);
    const priceText = formatNumber(stand.price);

    setTooltip({
      show: true,
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      text: `STAND ${stand.code} · ${statusText} · ${stand.currency} ${priceText}`,
    });
  };

  // `docs/03` §0.2: la ventana flotante se cierra con Escape.
  useEffect(() => {
    if (!detailOpen) return undefined;
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === 'Escape') setDetailOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [detailOpen]);

  if (loadError && stands.length === 0) return <section className="plan" id="plano"><div className="wrap"><h2>Plano de stands</h2><p role="status">No se pudo cargar el inventario.</p></div></section>;
  if (stands.length === 0) return <section className="plan" id="plano"><div className="wrap"><h2>Plano de stands</h2><p role="status">Cargando disponibilidad…</p></div></section>;

  return (
    <>
    <section className="plan" id="plano">
      <div className="wrap">
        <motion.div
          className="section-head"
          initial={{ opacity: 0, y: 24 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.5 }}
        >
          <span className="section-tag">Plano del pabellón</span>
          <h2>Elige tu ubicación</h2>
          <p>
            Plano oficial del Polideportivo Héroes de Octubre. Haz clic sobre
            cualquier stand para consultar medidas, disponibilidad y cotización inmediata.
          </p>
        </motion.div>

        <div className="plan-layout">
          {notice && <p role="status" className="panel-notice">{notice} <button type="button" className="btn btn-link" onClick={() => setNotice('')}>Cerrar</button></p>}
          <div className="arena-frame">
            <div className="venue-tag">
              <div className="venue-info-left">
                <strong>Polideportivo Héroes de Octubre</strong>
                <span>El Alto · Capacidad {stands.length} Stands</span>
              </div>
              <div className="stands-filter-btns">
                <button
                  type="button"
                  className={`btn-filter-stand ${filter === 'all' ? 'active' : ''}`}
                  aria-pressed={filter === 'all'}
                  onClick={() => setFilter('all')}
                >
                  Todos ({stands.length})
                </button>
                <button
                  type="button"
                  className={`btn-filter-stand ${filter === 'disponibles' ? 'active' : ''}`}
                  aria-pressed={filter === 'disponibles'}
                  onClick={() => setFilter('disponibles')}
                >
                  Disponibles ({availableCount})
                </button>
                <button
                  type="button"
                  className={`btn-filter-stand ${filter === 'reservados' ? 'active' : ''}`}
                  aria-pressed={filter === 'reservados'}
                  onClick={() => setFilter('reservados')}
                >
                  No disponibles ({unavailableCount})
                </button>
                <label className="stand-filter-select">Zona
                  <select value={zoneFilter} onChange={(event) => setZoneFilter(event.target.value)}>
                    <option value="">Todas</option>
                    {zones.map((zone) => <option key={zone} value={zone}>{zone}</option>)}
                  </select>
                </label>
                <label className="stand-filter-select">Tipo
                  <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                    <option value="">Todos</option>
                    {types.map((type) => <option key={type} value={type}>{type}</option>)}
                  </select>
                </label>
              </div>
            </div>

            <div
              className="arena-svg-container"
              ref={containerRef}
              onClick={handleMapClick}
              onMouseMove={handleMouseMove}
              onMouseLeave={() => setTooltip((prev) => ({ ...prev, show: false }))}
            >
              {tooltip.show && (
                <div
                  className="stand-hover-tooltip"
                  style={{ display: 'block', left: `${tooltip.x}px`, top: `${tooltip.y}px` }}
                >
                  {tooltip.text}
                </div>
              )}

              <MapViewport label="Controles para explorar el plano de stands">
              <ExpoArena label="Plano de stands del Polideportivo Héroes de Octubre">
                {stands.map((stand) => {
                  const coords = STAND_COORDS[stand.slot];
                  if (!coords) return null;
                  const isSelected = stand.id === selectedId;
                  const isDimmed =
                    (filter === 'disponibles' && stand.status !== 'disponible') ||
                    (filter === 'reservados' && stand.status === 'disponible') ||
                    (zoneFilter !== '' && stand.zone !== zoneFilter) ||
                    (typeFilter !== '' && stand.type !== typeFilter);

                  return (
                    <g
                      key={stand.id}
                      className={`stand-node ${standStateClass(stand.status)} ${isSelected ? 'active' : ''} ${isDimmed ? 'dimmed' : ''}`}
                      data-id={stand.id}
                      role="button"
                      tabIndex={isDimmed ? -1 : 0}
                      aria-pressed={isSelected}
                      aria-label={`Stand ${stand.code}, ${publicStatusLabel(stand.status)}, ${stand.size} metros cuadrados`}
                      onKeyDown={(e) => handleStandKeyDown(e, stand.id)}
                    >
                      <rect className="stand-box" x={coords.x} y={coords.y} width="34" height="24" rx="3" />
                      <text className="stand-num" x={coords.tx} y={coords.ty}>
                        {stand.id}
                      </text>
                    </g>
                  );
                })}
              </ExpoArena>
              </MapViewport>
            </div>

            <div className="legend">
              <div className="legend-item">
                <span className="legend-swatch" style={{ background: 'var(--brick)' }} /> Disponible
              </div>
              <div className="legend-item">
                <span className="legend-swatch" style={{ background: 'var(--safety)' }} /> Seleccionado / Activo
              </div>
              <div className="legend-item">
                <span className="legend-swatch" style={{ background: '#333028', border: '1px dashed #544f43' }} /> Reservado
              </div>
              <div className="legend-item">
                <span className="legend-swatch" style={{ background: '#632d28', border: '1px solid #c65b50' }} /> Vendido
              </div>
            </div>
          </div>

          <div className="stand-side">

          {/* Bandeja de selección (`docs/03` §1.1): stands elegidos, su opción y total referencial. */}
          <div className="stand-tray" aria-live="polite">
            <h3>Su selección ({selectionCount}/{maxSelection})</h3>
            {selectionCount === 0 ? (
              <p className="tray-empty">Aún no ha elegido stands. Puede elegir hasta {maxSelection}.</p>
            ) : (
              <>
                <ul>
                  {getSelection().map((item) => (
                    <li key={item.stand.id}>
                      <span className="tray-stand">STAND {item.stand.code}</span>
                      <span className="tray-option">{item.packageName}</span>
                      <span className="tray-price">{formatMoney(item.price, item.currency)}</span>
                      <button
                        type="button"
                        className="btn btn-link"
                        onClick={() => removeStand(item.stand.id)}
                        aria-label={`Quitar el stand ${item.stand.code} de la solicitud`}
                      >
                        Quitar
                      </button>
                    </li>
                  ))}
                </ul>
                {Object.entries(selectionTotalsByCurrency()).map(([currency, total]) => (
                  <p className="tray-total" key={currency}>
                    <span>Total referencial</span>
                    <span>{formatMoney(total, currency)}</span>
                  </p>
                ))}
                <p className="tray-note">El paquete incluye el stand y reemplaza su precio; nunca se suman.</p>
              </>
            )}
            <button type="button" className="btn btn-primary" style={{ width: '100%', justifyContent: 'center' }} disabled={selectionCount === 0} onClick={() => openRequestForm({ source: 'plano' })}>
              Continuar solicitud ({selectionCount})
            </button>
          </div>
          </div>
        </div>
      </div>
    </section>

    {/* Ventana flotante del stand (`docs/03` §0.2 y §1.1): modal centrado en
        escritorio y hoja a pantalla completa en móvil. */}
    {detailOpen && detailStand && (
      <div className="stand-detail-backdrop" role="presentation" onMouseDown={(event) => {
        if (event.target === event.currentTarget) setDetailOpen(false);
      }}>
        <section className="stand-info stand-detail-modal" role="dialog" aria-modal="true" aria-labelledby="stand-detail-title">
          <button className="public-request-close" type="button" onClick={() => setDetailOpen(false)} aria-label="Cerrar">×</button>
          <span className="stand-id">STAND {detailStand.code}</span>
          <h3 id="stand-detail-title">{detailStand.location_label ?? `Zona ${detailStand.zone}`} · {detailStand.type}</h3>

          <div className="stand-info-row">
            <span className="k">Estado</span>
            <span className="v">
              <span className={`status-pill ${detailStand.status === 'disponible' ? 'free' : detailStand.status === 'vendido' ? 'sold' : 'taken'}`}>
                {publicStatusLabel(detailStand.status)}
              </span>
            </span>
          </div>

          <div className="stand-info-row">
            <span className="k">Superficie</span>
            <span className="v">{detailStand.size} m²</span>
          </div>

          <div className="stand-info-row">
            <span className="k">Tarifa oficial</span>
            <span className="v">{formatMoney(Number(detailStand.price) / detailStand.size, detailStand.currency)} / m²</span>
          </div>

          <div className="stand-price">
            <span className="lbl">Inversión estimada:</span>
            <span className="amt">{formatMoney(estimatedPrice, detailStand.currency)}</span>
            <span className="cur">Precio publicado por EMC</span>
          </div>

          <label className="stand-package-option">
            Opción por stand
            <select value={selectedPackageId ?? ''} disabled={detailStand.status !== 'disponible'} onChange={(event) => {
              const pack = currentPackages.find((item) => item.id === Number(event.target.value)) ?? null;
              setSelectedPackageId(pack?.id ?? null);
              if (getSelection().some((item) => item.stand.id === detailStand.id)) {
                setPurchaseOption(detailStand.id, pack);
              }
            }}>
              <option value="">Stand con paquete básico</option>
              {currentPackages.map((pack) => <option key={pack.id} value={pack.id}>{pack.name} · {formatMoney(pack.price, pack.currency)}</option>)}
            </select>
          </label>

          <div className="stand-includes">
            <h4>Incluye:</h4>
            <ul>
              {detailStand.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}
            </ul>
          </div>

          <button type="button" className="btn btn-primary" style={{ width: '100%', justifyContent: 'center' }} disabled={detailStand.status !== 'disponible' || (selectionCount >= maxSelection && !getSelection().some((item) => item.stand.id === detailStand.id))} onClick={() => {
            if (getSelection().some((item) => item.stand.id === detailStand.id)) setPurchaseOption(detailStand.id, selectedPackage);
            else addStand(detailStand, selectedPackage);
          }}>
            {detailStand.status !== 'disponible' ? 'Stand no disponible' : getSelection().some((item) => item.stand.id === detailStand.id) ? 'Actualizar selección' : 'Seleccionar'}
          </button>
        </section>
      </div>
    )}
    </>
  );
}
