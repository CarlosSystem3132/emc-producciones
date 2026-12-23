import type { Lead, Package, Reservation, Stand, UserOut } from '../lib/types';
import { downloadCsv, reservationStatusLabel } from '../lib/format';

interface Props {
  user: UserOut;
  error: string;
  notice: string;
  reservations: Reservation[];
  leads: Lead[];
  stands: Stand[];
  packages: Package[];
  setError: (value: string) => void;
  setSelected: (row: Reservation) => void;
  setCreatingDirectSale: (value: boolean) => void;
  openSaleWindow: (lead: Lead) => void;
  effectiveExecutiveOfReservation: (row: Reservation) => number | null;
  companyNameOf: (id: number | null | undefined) => string;
  executiveLabel: (id: number | null | undefined) => string;
}

export default function ReservationsView({ user, error, notice, reservations, leads, stands, packages, setError, setSelected, setCreatingDirectSale, openSaleWindow, effectiveExecutiveOfReservation, companyNameOf, executiveLabel }: Props) {
  return (
    <section>
          <h1>Reservas y ventas</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          {user.role === 'admin' && <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingDirectSale(true); }}>Registrar venta directa</button><button className="btn btn-secondary" onClick={() => {
            const rows = [
              ['stand', 'oportunidad', 'empresa', 'paquete', 'estado', 'monto', 'anticipo', 'moneda', 'ejecutivo'],
              ...reservations.map((row) => {
                const lead = leads.find((item) => item.id === row.lead_id);
                return [
                  stands.find((item) => item.id === row.stand_id)?.code ?? `#${row.stand_id}`,
                  lead?.code ?? `#${row.lead_id}`,
                  companyNameOf(lead?.company_id),
                  packages.find((item) => item.id === row.package_id)?.name ?? 'Beneficios básicos',
                  row.status,
                  row.total_amount ?? '',
                  row.advance_amount ?? '',
                  row.currency ?? '$us',
                  executiveLabel(effectiveExecutiveOfReservation(row)),
                ];
              }),
            ];
            downloadCsv('reservas-ventas.csv', rows);
          }}>Exportar CSV</button></div>}
          <div className="panel-list">{reservations.map((reservation) => {
            const stand = stands.find((row) => row.id === reservation.stand_id);
            const lead = leads.find((row) => row.id === reservation.lead_id);
            return <div key={reservation.id} className="panel-list-row">
              <button type="button" className="panel-list-row-main" onClick={() => { setError(''); setSelected(reservation); }}>
                <strong>{stand?.code ?? `Stand #${reservation.stand_id}`} · {lead?.code ?? `#${reservation.lead_id}`}</strong>
                <span>{companyNameOf(lead?.company_id)} · {executiveLabel(effectiveExecutiveOfReservation(reservation))}</span>
                <small>{reservationStatusLabel(reservation.status)} · {reservation.currency ?? '$us'} {reservation.total_amount ?? 'Pendiente de venta'}{reservation.package_id ? ` · ${packages.find((item) => item.id === reservation.package_id)?.name ?? 'Paquete'}` : ' · Beneficios básicos'}</small>
              </button>
              {/* `docs/03` §4.3: «Abrir», «Liberar» y «Registrar venta» en la lista. */}
              <div className="panel-row-actions">
                {reservation.status === 'reservado' && lead && (
                  <button type="button" className="btn btn-secondary" onClick={() => { setError(''); openSaleWindow(lead); }}>Registrar venta</button>
                )}
              </div>
            </div>;
          })}{reservations.length === 0 && <p>No hay reservas asignadas.</p>}</div>
    </section>
  );
}
