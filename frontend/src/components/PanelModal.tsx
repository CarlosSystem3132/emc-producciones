import type { ReactNode } from 'react';

interface Props {
  children: ReactNode;
  /** Cierra la ventana (botón × y clic en el fondo, si `backdropClose`). */
  onClose: () => void;
  /** `aria-label` cuando el diálogo no tiene título con id. */
  label?: string;
  /** id del elemento de título (`aria-labelledby`). */
  titleId?: string;
  /** El clic en el fondo cierra solo si está habilitado (p. ej. no `busy`). */
  backdropClose?: boolean;
  /** Clase extra del diálogo (p. ej. `panel-import-modal`). */
  className?: string;
}

/** Ventana flotante compartida de los paneles (`docs/03` §0.2). */
export default function PanelModal({
  children,
  onClose,
  label,
  titleId,
  backdropClose = true,
  className,
}: Props) {
  return (
    <div
      className="panel-modal-backdrop"
      onMouseDown={(event) => {
        if (backdropClose && event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className={`panel-modal${className ? ` ${className}` : ''}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-label={titleId ? undefined : label}
      >
        <button className="panel-modal-close" onClick={onClose} aria-label="Cerrar">×</button>
        {children}
      </section>
    </div>
  );
}
