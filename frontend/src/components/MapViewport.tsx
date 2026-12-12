import { useRef, useState } from 'react';
import type { PointerEvent, ReactNode, WheelEvent } from 'react';

interface Props {
  children: ReactNode;
  label: string;
}

/** Viewport compartido para explorar el mismo plano con zoom y desplazamiento. */
export default function MapViewport({ children, label }: Props) {
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const drag = useRef<{ pointerId: number; x: number; y: number; startX: number; startY: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);

  function changeZoom(next: number) {
    const value = Math.min(3, Math.max(1, next));
    setZoom(value);
    if (value === 1) setOffset({ x: 0, y: 0 });
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    const target = event.target as HTMLElement;
    if (zoom === 1 || event.button !== 0 || target.closest('button, .stand-node')) return;
    drag.current = { pointerId: event.pointerId, x: event.clientX, y: event.clientY, startX: offset.x, startY: offset.y, moved: false };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const current = drag.current;
    if (!current || current.pointerId !== event.pointerId) return;
    const dx = event.clientX - current.x;
    const dy = event.clientY - current.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) current.moved = true;
    setOffset({ x: current.startX + dx, y: current.startY + dy });
  }

  function onPointerUp(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.pointerId !== event.pointerId) return;
    suppressClick.current = drag.current.moved;
    drag.current = null;
  }

  function onWheel(event: WheelEvent<HTMLDivElement>) {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    changeZoom(zoom + (event.deltaY < 0 ? 0.2 : -0.2));
  }

  return (
    <div className={`map-viewport${zoom > 1 ? ' is-zoomed' : ''}`} aria-label={label} onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp} onWheel={onWheel}
      onClickCapture={(event) => { if (suppressClick.current) { event.stopPropagation(); suppressClick.current = false; } }}>
      <div className="map-viewport-controls" aria-label="Controles del plano">
        <button type="button" aria-label="Acercar plano" onClick={() => changeZoom(zoom + 0.25)} disabled={zoom >= 3}>+</button>
        <span aria-live="polite">{Math.round(zoom * 100)}%</span>
        <button type="button" aria-label="Alejar plano" onClick={() => changeZoom(zoom - 0.25)} disabled={zoom <= 1}>−</button>
        <button type="button" aria-label="Restablecer plano" onClick={() => changeZoom(1)}>Restablecer</button>
      </div>
      <div className="map-viewport-content" style={{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})` }}>
        {children}
      </div>
    </div>
  );
}
