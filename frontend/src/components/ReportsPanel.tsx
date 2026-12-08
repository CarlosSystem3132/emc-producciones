import { useCallback, useEffect, useState } from 'react';
import { apiGet, ApiError } from '../lib/api';
import type { ExecutiveOut, ExecutiveReportData, ReportData, Rubro } from '../lib/types';

/**
 * Reportes (`docs/03` §3.11 para el administrador y §4.5 «Mis reportes» para el
 * ejecutivo): ocupación, ventas, seguimiento y embudo, desempeño por ejecutivo y
 * origen de leads. Filtros de fecha, ejecutivo, rubro y país (solo admin);
 * «Exportar CSV» en ambos modos.
 */
interface ReportsPanelProps {
  mode: 'admin' | 'ejecutivo';
  executives?: ExecutiveOut[];
  rubros?: Rubro[];
  executiveId?: number | null;
  onExecutiveIdChange?: (value: number | null) => void;
}

function downloadCsv(name: string, rows: (string | number | null | undefined)[][]) {
  const quote = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`;
  const csv = rows.map((row) => row.map(quote).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

export default function ReportsPanel({ mode, executives = [], rubros = [], executiveId = null, onExecutiveIdChange }: ReportsPanelProps) {
  const isAdmin = mode === 'admin';
  const [report, setReport] = useState<ReportData | null>(null);
  const [execReport, setExecReport] = useState<ExecutiveReportData | null>(null);
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [rubroId, setRubroId] = useState('');
  const [country, setCountry] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    setBusy(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (since) params.set('since', `${since}T00:00:00Z`);
      if (until) params.set('until', `${until}T23:59:59Z`);
      if (isAdmin) {
        if (executiveId) params.set('executive_id', String(executiveId));
        if (rubroId) params.set('rubro_id', String(rubroId));
        if (country.trim()) params.set('country', country.trim());
      }
      const query = params.toString();
      if (isAdmin) {
        setReport(await apiGet<ReportData>(`/v1/admin/reports${query ? `?${query}` : ''}`, { auth: true }));
      } else {
        setExecReport(await apiGet<ExecutiveReportData>(`/v1/exec/reports${query ? `?${query}` : ''}`, { auth: true }));
      }
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudieron cargar los reportes.');
    } finally {
      setBusy(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [since, until, executiveId, rubroId, country, isAdmin]);

  // Recarga solo al aplicar filtros o al cambiar el ejecutivo («Ver desempeño»).
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void load(); }, [reloadKey, executiveId]);

  const exportAdminCsv = () => {
    if (!report) return;
    const rows: (string | number | null | undefined)[][] = [
      ['Reportes EMC — Expo El Alto 2027'],
      ['Desde', report.filters.since ?? '—', 'Hasta', report.filters.until ?? '—'],
      [],
      ['Ocupación por estado'], ['Estado', 'Stands'],
      ...Object.entries(report.occupancy.by_status).map(([status, count]) => [status, count]),
      [],
      ['Ocupación por zona'], ['Zona', 'Disponibles', 'Reservados', 'Vendidos', 'Total'],
      ...Object.entries(report.occupancy.by_zone).map(([zone, slot]) => [zone, slot.disponible, slot.reservado, slot.vendido, slot.total]),
      [],
      ['Ocupación por tipo'], ['Tipo', 'Disponibles', 'Reservados', 'Vendidos', 'Total'],
      ...Object.entries(report.occupancy.by_type).map(([type, slot]) => [type, slot.disponible, slot.reservado, slot.vendido, slot.total]),
      [],
      ['Ventas', `Cantidad ${report.sales.count}`, `Monto ${report.sales.amount}`, `Anticipos ${report.sales.advance}`],
      ['Por paquete', 'Ventas', 'Monto'],
      ...report.sales.by_package.map((row) => [row.package, row.sales, row.amount]),
      ['Por ejecutivo', 'Ventas', 'Monto'],
      ...report.sales.by_executive.map((row) => [row.full_name, row.sales, row.amount]),
      ['Por rubro', 'Ventas', 'Monto'],
      ...report.sales.by_rubro.map((row) => [row.name, row.sales, row.amount]),
      [],
      ['Seguimiento y embudo'], ['Etapa', 'Oportunidades'],
      ...Object.entries(report.funnel).map(([stage, count]) => [stage, count]),
      [],
      ['Desempeño por ejecutivo'],
      ['Ejecutivo', 'Oportunidades', 'Abiertas', 'Primer contacto (h)', 'Ventas', 'Monto', 'Meta'],
      ...report.executives.map((row) => [row.full_name, row.opportunities, row.open_leads, row.first_contact_hours ?? '—', row.sales, row.sales_amount, row.sales_goal ?? '—']),
      [],
      ['Origen de leads'], ['Origen', 'Oportunidades'],
      ...Object.entries(report.origins).map(([origin, count]) => [origin, count]),
    ];
    downloadCsv('reportes-emc.csv', rows);
  };

  const exportExecCsv = () => {
    if (!execReport) return;
    const rows: (string | number | null | undefined)[][] = [
      ['Mis reportes — Expo El Alto 2027'],
      ['Desde', since || '—', 'Hasta', until || '—'],
      [],
      ['Ocupación general'], ['Estado', 'Stands'],
      ...Object.entries(execReport.occupancy.by_status).map(([status, count]) => [status, count]),
      [],
      ['Mis oportunidades por etapa'], ['Etapa', 'Oportunidades'],
      ...Object.entries(execReport.funnel).map(([stage, count]) => [stage, count]),
      [],
      ['Mis ventas', `Cantidad ${execReport.sales.count}`, `Monto ${execReport.sales.amount}`, `Anticipos ${execReport.sales.advance}`],
      ['Por paquete', 'Ventas', 'Monto'],
      ...execReport.sales.by_package.map((row) => [row.package, row.sales, row.amount]),
      [],
      ['Mi progreso', `Ventas ${execReport.sales.count}`, `Meta ${execReport.sales_goal ?? '—'}`],
    ];
    downloadCsv('mis-reportes-emc.csv', rows);
  };

  return <section>
    <h1>{isAdmin ? 'Reportes' : 'Mis reportes'}</h1>
    {error && <p role="alert">{error}</p>}
    <div className="panel-toolbar">
      <label>Desde<input type="date" value={since} onChange={(event) => setSince(event.target.value)} /></label>
      <label>Hasta<input type="date" value={until} onChange={(event) => setUntil(event.target.value)} /></label>
      {isAdmin && <>
        <label>Ejecutivo<select value={executiveId ?? ''} onChange={(event) => onExecutiveIdChange?.(event.target.value ? Number(event.target.value) : null)}><option value="">Todos</option>{executives.map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
        <label>Rubro<select value={rubroId} onChange={(event) => setRubroId(event.target.value)}><option value="">Todos</option>{rubros.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>País<input value={country} onChange={(event) => setCountry(event.target.value)} maxLength={60} placeholder="Todos" /></label>
      </>}
      <button className="btn btn-secondary" disabled={busy} onClick={() => setReloadKey((key) => key + 1)}>{busy ? 'Cargando…' : 'Aplicar filtros'}</button>
      <button className="btn btn-primary" disabled={isAdmin ? !report : !execReport} onClick={isAdmin ? exportAdminCsv : exportExecCsv}>Exportar CSV</button>
    </div>

    {execReport && !isAdmin && <>
      <h2>Ocupación general</h2>
      <div className="panel-list">
        {Object.entries(execReport.occupancy.by_status).map(([status, count]) => (
          <article key={status}><strong>{status.replaceAll('_', ' ')}</strong><span>{count} stands</span></article>
        ))}
      </div>
      <h2>Mis oportunidades por etapa</h2>
      <div className="panel-list">
        {Object.entries(execReport.funnel).map(([stage, count]) => <article key={stage}><strong>{stage.replaceAll('_', ' ')}</strong><span>{count} oportunidades</span></article>)}
        {Object.keys(execReport.funnel).length === 0 && <p>Sin oportunidades en el periodo.</p>}
      </div>
      <h2>Mis ventas</h2>
      <div className="panel-kpis">
        <article><span>Ventas</span><strong>{execReport.sales.count}</strong></article>
        <article><span>Monto</span><strong>$us {execReport.sales.amount.toLocaleString('es-BO')}</strong></article>
        <article><span>Anticipos</span><strong>$us {execReport.sales.advance.toLocaleString('es-BO')}</strong></article>
        <article><span>Mi progreso</span><strong>{execReport.sales_goal ? `${execReport.sales.count}/${execReport.sales_goal} ventas` : 'Sin meta'}</strong></article>
      </div>
      <h3>Por paquete</h3>
      <div className="panel-list">
        {execReport.sales.by_package.map((row) => <article key={row.package}><strong>{row.package}</strong><span>{row.sales} ventas · $us {row.amount.toLocaleString('es-BO')}</span></article>)}
        {execReport.sales.by_package.length === 0 && <p>Sin ventas en el periodo.</p>}
      </div>
      {Object.keys(execReport.origins).length > 0 && <><h2>Origen de mis leads</h2><div className="panel-list">
        {Object.entries(execReport.origins).map(([origin, count]) => <article key={origin}><strong>{origin}</strong><span>{count} oportunidades</span></article>)}
      </div></>}
    </>}

    {report && isAdmin && <>
      <h2>Ocupación</h2>
      <div className="panel-list">
        {Object.entries(report.occupancy.by_status).map(([status, count]) => (
          <article key={status}><strong>{status.replaceAll('_', ' ')}</strong><span>{count} stands</span></article>
        ))}
      </div>
      <h3>Por zona</h3>
      <div className="panel-list">
        {Object.entries(report.occupancy.by_zone).map(([zone, slot]) => (
          <article key={zone}><strong>{zone}</strong><span>{slot.disponible} disp. · {slot.reservado} res. · {slot.vendido} vend. · {slot.total} total</span></article>
        ))}
      </div>
      <h3>Por tipo</h3>
      <div className="panel-list">
        {Object.entries(report.occupancy.by_type).map(([type, slot]) => (
          <article key={type}><strong>{type}</strong><span>{slot.disponible} disp. · {slot.reservado} res. · {slot.vendido} vend. · {slot.total} total</span></article>
        ))}
      </div>

      <h2>Ventas</h2>
      <div className="panel-kpis">
        <article><span>Ventas</span><strong>{report.sales.count}</strong></article>
        <article><span>Monto</span><strong>$us {report.sales.amount.toLocaleString('es-BO')}</strong></article>
        <article><span>Anticipos</span><strong>$us {report.sales.advance.toLocaleString('es-BO')}</strong></article>
      </div>
      <h3>Por paquete</h3>
      <div className="panel-list">
        {report.sales.by_package.map((row) => <article key={row.package}><strong>{row.package}</strong><span>{row.sales} ventas · $us {row.amount.toLocaleString('es-BO')}</span></article>)}
        {report.sales.by_package.length === 0 && <p>Sin ventas en el periodo.</p>}
      </div>
      <h3>Por ejecutivo</h3>
      <div className="panel-list">
        {report.sales.by_executive.map((row) => <article key={row.user_id}><strong>{row.full_name}</strong><span>{row.sales} ventas · $us {row.amount.toLocaleString('es-BO')}</span></article>)}
        {report.sales.by_executive.length === 0 && <p>Sin ventas en el periodo.</p>}
      </div>
      <h3>Por rubro</h3>
      <div className="panel-list">
        {report.sales.by_rubro.map((row) => <article key={row.rubro_id ?? 'sin-rubro'}><strong>{row.name}</strong><span>{row.sales} ventas · $us {row.amount.toLocaleString('es-BO')}</span></article>)}
        {report.sales.by_rubro.length === 0 && <p>Sin ventas en el periodo.</p>}
      </div>

      <h2>Seguimiento y embudo</h2>
      <div className="panel-list">
        {Object.entries(report.funnel).map(([stage, count]) => <article key={stage}><strong>{stage.replaceAll('_', ' ')}</strong><span>{count} oportunidades</span></article>)}
        {Object.keys(report.funnel).length === 0 && <p>Sin oportunidades en el periodo.</p>}
      </div>

      <h2>Desempeño por ejecutivo</h2>
      <div className="panel-list">
        {report.executives.map((row) => <article key={row.user_id}>
          <strong>{row.full_name}</strong>
          <span>{row.opportunities} oportunidades · {row.open_leads} abiertas · primer contacto {row.first_contact_hours === null ? '—' : `${row.first_contact_hours} h`} · {row.sales} ventas · $us {row.sales_amount.toLocaleString('es-BO')} · meta {row.sales_goal ?? '—'}</span>
        </article>)}
        {report.executives.length === 0 && <p>Sin ejecutivos con actividad en el periodo.</p>}
      </div>

      <h2>Origen de leads</h2>
      <div className="panel-list">
        {Object.entries(report.origins).map(([origin, count]) => <article key={origin}><strong>{origin}</strong><span>{count} oportunidades</span></article>)}
        {Object.keys(report.origins).length === 0 && <p>Sin leads en el periodo.</p>}
      </div>
    </>}
  </section>;
}
