import { useEffect, useState, useRef } from 'react';
import type { KeyboardEvent, MouseEvent } from 'react';
import { motion } from 'framer-motion';
import { STAND_COORDS } from '../lib/planoGeometry';
import ExpoArena from './ExpoArena';
import { apiGet } from '../lib/api';
import type { PublicPackage, PublicStand } from '../lib/types';
import { addStand, dropIfUnavailable, getSelection, openRequestForm, packagesForStand, setPurchaseOption, subscribeSelection } from '../lib/publicState';

interface StandItem extends PublicStand {
  slot: number;
  size: number;
  reserved: boolean;
}




export default function InteractivePlano() {
  const [stands, setStands] = useState<StandItem[]>([]);
  const [packages, setPackages] = useState<PublicPackage[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selectedPackageId, setSelectedPackageId] = useState<number | null>(null);
  const [selectionCount, setSelectionCount] = useState(0);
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
    const unsubscribe = subscribeSelection(() => setSelectionCount(getSelection().length));
    void update();
    const timer = window.setInterval(update, 15_000);
    return () => { active = false; window.clearInterval(timer); unsubscribe(); };
  }, []);

  const availableCount = stands.filter((stand) => stand.status === 'disponible').length;
  const unavailableCount = stands.length - availableCount;
  const zones = [...new Set(stands.map((stand) => stand.zone))].sort();
  const types = [...new Set(stands.map((stand) => stand.type))].sort();
  const currentStand = stands.find((stand) => stand.id === selectedId) ?? stands[0];
  const currentPackages = currentStand ? packagesForStand(currentStand, packages) : [];
  const selectedPackage = currentPackages.find((pack) => pack.id === selectedPackageId) ?? null;
  const estimatedPrice = currentStand
    ? Number(selectedPackage?.price ?? currentStand.price)
    : 0;

  const handleMapClick = (e: MouseEvent<HTMLDivElement>) => {
    const target = (e.target as HTMLElement).closest('.stand-node');
    if (target) {
      const id = parseInt(target.getAttribute('data-id') || '', 10);
      if (id) {
        setSelectedId(id);
        setSelectedPackageId(getSelection().find((item) => item.stand.id === id)?.packageId ?? null);
      }
    }
  };

  const handleStandKeyDown = (e: KeyboardEvent<SVGGElement>, id: number) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      setSelectedId(id);
      setSelectedPackageId(getSelection().find((item) => item.stand.id === id)?.packageId ?? null);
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
    const statusText = stand.status === 'vendido' ? 'Vendido' : stand.reserved ? 'Reservado' : 'Disponible';
    const priceText = Number(stand.price).toLocaleString('es-BO');

    setTooltip({
      show: true,
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
      text: `STAND ${stand.code} · ${statusText} · ${stand.currency} ${priceText}`,
    });
  };

  if (loadError && stands.length === 0) return <section className="plan" id="plano"><div className="wrap"><h2>Plano de stands</h2><p role="status">No se pudo cargar el inventario.</p></div></section>;
  if (!currentStand) return <section className="plan" id="plano"><div className="wrap"><h2>Plano de stands</h2><p role="status">Cargando disponibilidad…</p></div></section>;

  return (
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
                      className={`stand-node ${stand.status !== 'disponible' ? 'reserved' : ''} ${isSelected ? 'active' : ''} ${isDimmed ? 'dimmed' : ''}`}
                      data-id={stand.id}
                      role="button"
                      tabIndex={isDimmed ? -1 : 0}
                      aria-pressed={isSelected}
                      aria-label={`Stand ${stand.code}, ${stand.status}, ${stand.size} metros cuadrados`}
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
            </div>
          </div>

          <div className="stand-info" id="standInfo" aria-live="polite">
            <span className="stand-id">STAND {currentStand.code}</span>
            <h3>{currentStand.location_label ?? `Zona ${currentStand.zone}`} · {currentStand.type}</h3>

            <div className="stand-info-row">
              <span className="k">Estado</span>
              <span className="v">
                <span className={`status-pill ${currentStand.reserved ? 'taken' : 'free'}`}>
                  {currentStand.status === 'vendido' ? 'Vendido' : currentStand.reserved ? 'Reservado' : 'Disponible'}
                </span>
              </span>
            </div>

            <div className="stand-info-row">
              <span className="k">Superficie</span>
              <span className="v">{currentStand.size} m²</span>
            </div>

            <div className="stand-info-row">
              <span className="k">Tarifa oficial</span>
              <span className="v">{currentStand.currency} {(Number(currentStand.price) / currentStand.size).toLocaleString('es-BO')} / m²</span>
            </div>

            <div className="stand-price">
              <span className="lbl">Inversión estimada:</span>
              <span className="amt">{currentStand.currency} {estimatedPrice.toLocaleString('es-BO')}</span>
              <span className="cur">Precio publicado por EMC</span>
            </div>

            <label className="stand-package-option">
              Opción por stand
              <select value={selectedPackageId ?? ''} disabled={currentStand.status !== 'disponible'} onChange={(event) => {
                const pack = currentPackages.find((item) => item.id === Number(event.target.value)) ?? null;
                setSelectedPackageId(pack?.id ?? null);
                if (getSelection().some((item) => item.stand.id === currentStand.id)) {
                  setPurchaseOption(currentStand.id, pack);
                }
              }}>
                <option value="">Stand con paquete básico</option>
                {currentPackages.map((pack) => <option key={pack.id} value={pack.id}>{pack.name} · {pack.currency} {Number(pack.price).toLocaleString('es-BO')}</option>)}
              </select>
            </label>

            <div className="stand-includes">
              <h4>Incluye:</h4>
              <ul>
                {currentStand.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}
              </ul>
            </div>

            <button type="button" className="btn btn-primary" style={{ width: '100%', justifyContent: 'center' }} disabled={currentStand.status !== 'disponible' || (selectionCount >= 3 && !getSelection().some((item) => item.stand.id === currentStand.id))} onClick={() => {
              if (getSelection().some((item) => item.stand.id === currentStand.id)) setPurchaseOption(currentStand.id, selectedPackage);
              else addStand(currentStand, selectedPackage);
            }}>
              {currentStand.status !== 'disponible' ? 'Stand no disponible' : getSelection().some((item) => item.stand.id === currentStand.id) ? 'Actualizar selección' : 'Agregar a la solicitud'}
            </button>
            <button type="button" className="btn btn-outline" style={{ width: '100%', justifyContent: 'center', marginTop: '.5rem' }} disabled={selectionCount === 0} onClick={() => openRequestForm({ source: 'plano' })}>
              Continuar solicitud ({selectionCount})
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
