import type { Package } from '../lib/types';
import { formatMoney } from '../lib/format';

interface Props {
  error: string;
  notice: string;
  busy: boolean;
  orderedPackages: Package[];
  dragPackageId: number | null;
  setDragPackageId: (id: number | null) => void;
  movePackage: (id: number, index: number) => Promise<void>;
  setSelected: (row: Package) => void;
  setError: (value: string) => void;
  setCreatingPackage: (value: boolean) => void;
}

export default function PackagesView({ error, notice, busy, orderedPackages, dragPackageId, setDragPackageId, movePackage, setSelected, setError, setCreatingPackage }: Props) {
  return (
    <section>
          <h1>Paquetes comerciales</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingPackage(true); }}>Crear paquete</button></div>
          <p className="panel-hint">Arrastra los paquetes o usa las flechas para «Reordenar».</p>
          <div className="panel-list">{orderedPackages.map((item, index) => (
            <div
              key={item.id}
              className={`panel-list-row panel-drag-row${dragPackageId === item.id ? ' is-dragging' : ''}`}
              draggable
              onDragStart={() => setDragPackageId(item.id)}
              onDragOver={(event) => event.preventDefault()}
              onDrop={() => { if (dragPackageId !== null) { void movePackage(dragPackageId, index); setDragPackageId(null); } }}
              onDragEnd={() => setDragPackageId(null)}
            >
              <button onClick={() => { setError(''); setSelected(item); }}>
                <strong>{item.name}</strong><span>{formatMoney(item.price, item.currency)}</span>
                <small>{item.active ? 'Activo' : 'Archivado'} · {item.applies_to}{item.description ? ` · ${item.description}` : ''}</small>
              </button>
              <div className="panel-row-actions">
                <button type="button" className="btn btn-secondary" disabled={busy || index === 0} onClick={() => void movePackage(item.id, index - 1)} aria-label={`Subir ${item.name}`}>↑</button>
                <button type="button" className="btn btn-secondary" disabled={busy || index === orderedPackages.length - 1} onClick={() => void movePackage(item.id, index + 1)} aria-label={`Bajar ${item.name}`}>↓</button>
              </div>
            </div>
          ))}{orderedPackages.length === 0 && <p>No hay paquetes cargados.</p>}</div>
    </section>
  );
}
