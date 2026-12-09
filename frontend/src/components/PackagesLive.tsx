import { useEffect, useState } from 'react';
import { apiGet } from '../lib/api';
import { formatMoney } from '../lib/format';
import type { PublicPackage } from '../lib/types';

export default function PackagesLive() {
  const [items, setItems] = useState<PublicPackage[]>([]);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    apiGet<{ items: PublicPackage[] }>('/v1/public/packages')
      .then((response) => { if (active) setItems(response.items ?? []); })
      .catch(() => { if (active) setError(true); });
    return () => { active = false; };
  }, []);

  return (
    <section className="packages" id="paquetes">
      <div className="wrap">
        <div className="section-head">
          <span className="section-tag">Participación Comercial</span>
          <h2>Paquetes para expositores</h2>
          <p>Precios y beneficios vigentes publicados por la organización.</p>
        </div>
        {error ? <p role="status">No se pudieron cargar los paquetes. Intente nuevamente más tarde.</p> : (
          <div className="pkg-grid">
            {items.map((item, index) => (
              <article className={`pkg-card ${index === 1 ? 'featured' : ''}`} key={item.id}>
                <div className="pkg-name">{item.name}</div>
                <div className="pkg-price">{formatMoney(item.price, item.currency)}</div>
                {item.description && <p>{item.description}</p>}
                <ul className="pkg-feats">{item.benefits.map((benefit) => <li key={benefit}>{benefit}</li>)}</ul>
                <p>Aplica a: {item.applies_to === 'ambos' ? 'interior y exterior' : item.applies_to}</p>
                <a href="#plano" className="btn btn-outline" style={{ width: '100%', justifyContent: 'center' }}>Ver stands disponibles</a>
              </article>
            ))}
            {items.length === 0 && <p>No hay paquetes publicados.</p>}
          </div>
        )}
        <div className="stand-rate"><a href="#plano" className="btn btn-primary">Ver plano de stands</a></div>
      </div>
    </section>
  );
}
