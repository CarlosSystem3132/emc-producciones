import type { Lead } from '../lib/types';
import { SEGUIMIENTO_LABELS } from '../lib/format';

interface Props {
  leads: Lead[];
  setSelected: (lead: Lead) => void;
  effectiveExecutiveOfLead: (lead: Lead) => number | null;
  companyNameOf: (id: number | null | undefined) => string;
  executiveLabel: (id: number | null | undefined) => string;
}

export default function OpportunitiesView({ leads, setSelected, effectiveExecutiveOfLead, companyNameOf, executiveLabel }: Props) {
  return (
    <section>
          <h1>Oportunidades</h1>
          <div className="panel-list">{leads.map((lead) => (
            <button key={lead.id} onClick={() => setSelected(lead)}>
              <strong>{lead.code} · {companyNameOf(lead.company_id)}</strong>
              <span>{SEGUIMIENTO_LABELS[lead.stage] ?? lead.stage} · {executiveLabel(effectiveExecutiveOfLead(lead))}</span>
              <small>{lead.message ?? 'Solicitud comercial'}</small>
            </button>
          ))}{leads.length === 0 && <p>No hay oportunidades asignadas.</p>}</div>
    </section>
  );
}
