import type { ReactNode } from 'react';

interface Props {
  children: ReactNode;
  label: string;
}

/** Fondo común del plano oficial para el sitio público y los paneles. */
export default function ExpoArena({ children, label }: Props) {
  return (
    <svg className="arena-map-svg" viewBox="90 60 500 520" xmlns="http://www.w3.org/2000/svg" role="group" aria-label={label}>
      <rect x="90" y="60" width="500" height="520" fill="#14120f" />
      <ellipse cx="340" cy="330" rx="245" ry="230" fill="#1e1b16" stroke="#484133" strokeWidth="2" />
      <ellipse cx="340" cy="330" rx="230" ry="215" fill="#28241c" stroke="#544c3c" strokeWidth="1.5" />
      <text x="340" y="114" fill="#c9c4b6" fontSize="9" fontFamily="'JetBrains Mono',monospace" fontWeight="700" letterSpacing="1.5" textAnchor="middle">ESCENARIO / ZONA PREFERENCIAL</text>
      <ellipse cx="340" cy="330" rx="210" ry="195" fill="#181511" stroke="#fbf8f2" strokeWidth="2.5" />
      <ellipse cx="340" cy="330" rx="202" ry="187" fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="1" strokeDasharray="4,4" />
      <rect x="256" y="200" width="168" height="288" rx="5" fill="rgba(0,0,0,0.12)" stroke="#fbf8f2" strokeWidth="1.5" strokeDasharray="4,3" />
      <rect x="258" y="320" width="164" height="20" fill="rgba(0,0,0,0.22)" rx="2" />
      <text x="340" y="333" fill="rgba(255,255,255,0.85)" fontSize="8" fontFamily="'JetBrains Mono',monospace" fontWeight="700" letterSpacing="2" textAnchor="middle">PASILLO</text>
      <text x="340" y="156" fill="#fff" fontSize="8.5" fontFamily="'JetBrains Mono',monospace" fontWeight="700" letterSpacing="1.5" textAnchor="middle">▲ ACCESO NORTE ▲</text>
      <text x="340" y="555" fill="#e8e4d8" fontSize="8.5" fontFamily="'JetBrains Mono',monospace" fontWeight="700" letterSpacing="1.5" textAnchor="middle">▼ ACCESO PRINCIPAL SUR ▼</text>
      {children}
    </svg>
  );
}
