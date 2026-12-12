import type { KeyboardEvent } from 'react';
import { STAND_COORDS } from '../lib/planoGeometry';
import type { Stand } from '../lib/types';
import ExpoArena from './ExpoArena';
import MapViewport from './MapViewport';

interface Props {
  stands: Stand[];
  onSelect: (stand: Stand) => void;
}

function slotOf(stand: Stand, index: number): number {
  const match = /([0-9]{1,2})s*$/.exec(stand.map_ref ?? '');
  const slot = match ? Number(match[1]) : NaN;
  return Number.isInteger(slot) && slot >= 1 && slot <= 52 ? slot : index + 1;
}

export default function StandMap({ stands, onSelect }: Props) {
  const ordered = [...stands].sort((a, b) => a.id - b.id);
  const handleKeyDown = (event: KeyboardEvent<SVGGElement>, stand: Stand) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onSelect(stand);
    }
  };

  return (
    <div className="panel-map-wrap">
      <div className="arena-svg-container">
        <MapViewport label="Controles para explorar el plano de stands">
        <ExpoArena label="Plano interactivo de stands">
          {ordered.map((stand, index) => {
            const coords = STAND_COORDS[slotOf(stand, index)];
            if (!coords) return null;
            const stateClass = !stand.enabled ? 'disabled' : stand.status === 'vendido' ? 'sold' : stand.status === 'bloqueado_temporal' ? 'held' : stand.status === 'reservado' ? 'reserved' : 'available';
            return (
              <g key={stand.id} className={`stand-node ${stateClass}`} role="button" tabIndex={0}
                aria-label={`Stand ${stand.code}, ${stand.enabled ? stand.status : 'inhabilitado'}`} onClick={() => onSelect(stand)}
                onKeyDown={(event) => handleKeyDown(event, stand)}>
                <rect className="stand-box" x={coords.x} y={coords.y} width="34" height="24" rx="3" />
                <text className="stand-num" x={coords.tx} y={coords.ty}>{stand.code.replace(/\D/g, '') || stand.code}</text>
              </g>
            );
          })}
        </ExpoArena>
        </MapViewport>
      </div>
      <div className="panel-map-legend" aria-label="Estados">
        <span><i className="available" /> Disponible</span>
        <span><i className="held" /> Bloqueado temporal</span>
        <span><i className="reserved" /> Reservado</span>
        <span><i className="sold" /> Vendido</span>
        <span><i className="disabled" /> Inhabilitado</span>
      </div>
    </div>
  );
}
