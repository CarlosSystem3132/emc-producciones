import { useState } from 'react';
import type { SubmitEvent } from 'react';
import type { Company, Rubro } from '../lib/types';
import { SEGUIMIENTO_LABELS } from '../lib/format';

interface Props {
  companies: Company[];
  rubros: Rubro[];
  role: 'admin' | 'ejecutivo';
}

interface Strategy {
  title: string;
  focus: string;
  steps: string[];
}

const EXAMPLE_PROFILE = {
  experience: 'Experiencia en ventas consultivas y seguimiento de oportunidades.',
  specialty: 'Inmobiliaria y construcción.',
  goal: 'Mejorar el seguimiento y avanzar las oportunidades comerciales.',
  prompt: 'Ayúdame a preparar conversaciones de venta consultiva. Prioriza las empresas con seguimiento pendiente, sugiere preguntas para conocer sus necesidades y propone próximos pasos concretos. Basa las recomendaciones en información registrada, no inventes precios ni disponibilidad y señala qué debo confirmar con el cliente.',
};

const STRATEGIES: Strategy[] = [
  {
    title: 'Prospección consultiva',
    focus: 'Conocer la necesidad y a las personas que participan en la decisión.',
    steps: ['Revisar el historial y el contacto principal.', 'Preparar preguntas abiertas sobre objetivos, plazos y necesidades.', 'Cerrar la conversación con una próxima acción y fecha.'],
  },
  {
    title: 'Negociación basada en valor',
    focus: 'Conectar la propuesta con las prioridades que el cliente haya confirmado.',
    steps: ['Resumir los puntos acordados y los pendientes.', 'Aclarar dudas antes de hablar de condiciones o alternativas.', 'Registrar objeciones y validar el siguiente paso con el cliente.'],
  },
  {
    title: 'Cierre y seguimiento',
    focus: 'Facilitar una decisión informada y mantener continuidad comercial.',
    steps: ['Confirmar decisores, criterios de decisión y tiempos.', 'Resolver preguntas pendientes con información verificada.', 'Acordar el seguimiento y registrar compromisos en la oportunidad.'],
  },
];

function companyPlan(stage: string | null, strategyIndex: number): string {
  const isNew = stage === 'nuevo' || stage === 'invitada' || stage === 'sin_seguimiento';
  const isNegotiating = stage === 'negociacion' || stage === 'reservado';
  if (strategyIndex === 0) {
    return isNew
      ? 'Validar contacto, necesidad e interés; acordar una próxima acción.'
      : 'Revisar la última actividad y confirmar si hay una necesidad nueva.';
  }
  if (strategyIndex === 1) {
    return isNegotiating
      ? 'Repasar acuerdos pendientes y confirmar condiciones con el cliente.'
      : 'Conectar la conversación con necesidades previamente confirmadas.';
  }
  return isNegotiating
    ? 'Confirmar próximos pasos y registrar los compromisos de ambas partes.'
    : 'Definir una fecha de seguimiento y el dato que falta validar.';
}

export default function SalesAgentsPanel({ companies, rubros, role }: Props) {
  const [experience, setExperience] = useState('');
  const [specialty, setSpecialty] = useState('');
  const [goal, setGoal] = useState('');
  const [prompt, setPrompt] = useState('');
  const [generation, setGeneration] = useState(0);
  const rubroById = new Map(rubros.map((item) => [item.id, item.name]));

  function clearForm() {
    setExperience('');
    setSpecialty('');
    setGoal('');
    setPrompt('');
    setGeneration(0);
  }

  function useExample() {
    setExperience(EXAMPLE_PROFILE.experience);
    setSpecialty(EXAMPLE_PROFILE.specialty);
    setGoal(EXAMPLE_PROFILE.goal);
    setPrompt(EXAMPLE_PROFILE.prompt);
  }

  function generateStrategies(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setGeneration((current) => current + 1);
  }

  return (
    <section className="sales-agents-page">
      <div className="sales-agents-heading">
        <div>
          <span className="section-tag">Herramienta de apoyo comercial</span>
          <h1>Agentes IA</h1>
          <p>Prepara estrategias de venta y planes de negociación para las empresas de tu cartera.</p>
        </div>
      </div>

      <form className="sales-agents-form" onSubmit={generateStrategies}>
        <h2>Configura tu agente</h2>
        <p>Describe tu experiencia, especialidad y objetivos para orientar las estrategias.</p>
        <div className="sales-agents-fields">
          <label>Experiencia comercial
            <input value={experience} onChange={(event) => setExperience(event.target.value)} placeholder="Fortalezas y tipo de negociación…" maxLength={500} />
          </label>
          <label>Rubro o especialidad
            <input value={specialty} onChange={(event) => setSpecialty(event.target.value)} placeholder="Sectores o tipos de empresas que atiendes…" maxLength={300} />
          </label>
          <label>Objetivo de ventas
            <input value={goal} onChange={(event) => setGoal(event.target.value)} placeholder="Describe tu objetivo comercial…" maxLength={300} />
          </label>
        </div>
        <label className="sales-agents-prompt">Prompt del agente
          <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} rows={5} maxLength={4000} placeholder="Indica cómo quieres que te ayude, qué debe priorizar y cómo preparar las negociaciones. No incluyas contraseñas ni información sensible." />
          <small>{prompt.length}/4000 caracteres</small>
        </label>
        <details className="sales-agents-example">
          <summary>Prompt de ejemplo</summary>
          <p>{EXAMPLE_PROFILE.prompt}</p>
          <button className="btn btn-secondary" type="button" onClick={useExample}>Cargar ejemplo</button>
        </details>
        <div className="sales-agents-actions">
          <button className="btn btn-primary" type="submit">Generar estrategia</button>
          <button className="btn btn-secondary" type="button" onClick={clearForm}>Limpiar</button>
        </div>
      </form>

      <section className="sales-agents-portfolio">
        <div className="sales-agents-section-heading">
          <div><h2>{role === 'admin' ? 'Empresas del equipo' : 'Empresas de mi cartera'}</h2><p>{companies.length} empresas disponibles</p></div>
        </div>
        {companies.length === 0 ? <p className="sales-agents-empty">No hay empresas disponibles en esta cartera.</p> : (
          <div className="sales-agents-company-list">
            {companies.map((company) => (
              <article className="sales-agents-company" key={company.id}>
                <div className="sales-agents-company-title">
                  <div><h3>{company.legal_name}</h3><p>{company.city ? `${company.city}, ` : ''}{company.country}</p></div>
                  <span className="sales-agents-stage">{SEGUIMIENTO_LABELS[company.seguimiento ?? 'sin_seguimiento'] ?? 'Sin seguimiento'}</span>
                </div>
                <dl>
                  <div><dt>Rubro</dt><dd>{company.rubro_id ? rubroById.get(company.rubro_id) ?? '—' : '—'}</dd></div>
                </dl>
                <div className="sales-agents-company-plans">
                  <h4>Plan de negociación por enfoque</h4>
                  {generation === 0 ? <p className="sales-agents-pending">Genera una estrategia para ver los planes sugeridos.</p> : STRATEGIES.map((strategy, index) => (
                    <p key={strategy.title}><strong>{strategy.title}:</strong> {companyPlan(company.seguimiento, index)}</p>
                  ))}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className={`sales-agents-strategy${generation > 0 ? ' is-visible' : ''}`} aria-live="polite">
        <div className="sales-agents-section-heading">
          <div><span className="section-tag">{generation > 0 ? `Resultado ${generation}` : 'Resultado'}</span><h2>Estrategias de ventas</h2></div>
        </div>
        {generation > 0 ? <>
          <p className="sales-agents-demo-label">Sugerencias de referencia con plantillas locales. La generación con IA aún no está conectada.</p>
          <div className="sales-agents-strategy-grid">
            {STRATEGIES.map((strategy) => (
              <article className="sales-agents-strategy-card" key={strategy.title}>
                <span className="sales-agents-strategy-number">0{STRATEGIES.indexOf(strategy) + 1}</span>
                <h3>{strategy.title}</h3>
                <p>{strategy.focus}</p>
                <ol>{strategy.steps.map((step) => <li key={step}>{step}</li>)}</ol>
              </article>
            ))}
          </div>
        </> : <p>Completa el prompt y genera las estrategias para verlas aquí.</p>}
      </section>
    </section>
  );
}
