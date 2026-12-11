import { useState } from 'react';
import { apiDownload, ApiError } from '../lib/api';
import { downloadBlob } from '../lib/format';

/**
 * «Descargar respaldo» manual (`docs/03` §3.12 y §4.5): datos comerciales en
 * Excel (empresas, contactos, oportunidades, reservas y ventas). El ejecutivo
 * descarga solo su cartera; el administrador, todo (`docs/09` §17).
 */
export default function BackupButton({ mode }: { mode: 'admin' | 'ejecutivo' }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const download = async () => {
    setBusy(true);
    setError('');
    try {
      const path = mode === 'admin' ? '/v1/admin/backup' : '/v1/exec/backup';
      const { blob, filename } = await apiDownload(path, { auth: true });
      downloadBlob(filename ?? 'respaldo-emc.xlsx', blob);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo descargar el respaldo.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button className="btn btn-primary" disabled={busy} onClick={() => void download()}>
        {busy ? 'Preparando…' : 'Descargar respaldo'}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
