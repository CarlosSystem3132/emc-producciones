import type { ReactNode } from 'react';

interface Props {
  children: ReactNode;
  label: string;
}

/**
 * Viewport simple para el plano de stands.
 * Se ha eliminado toda la lógica de zoom, desplazamiento (pan) y controles,
 * dejando únicamente un contenedor accesible y centrado según `panel.css`.
 */
export default function MapViewport({ children, label }: Props) {
  return (
    <div className="map-viewport" aria-label={label}>
      <div className="map-viewport-content">
        {children}
      </div>
    </div>
  );
}
