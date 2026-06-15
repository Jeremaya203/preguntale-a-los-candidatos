'use client';
import { useState } from 'react';

// ─── Tipos (espejo de AnalisisViabilidad del backend) ───────────────────────
export type Veredicto = 'viable' | 'condicionada' | 'inviable' | 'sin_datos';

export interface Dimension {
  veredicto: Veredicto;
  justificacion: string;
  fuentes_citadas: string[];
  condiciones: string[] | null;
}

export interface ViabilidadData {
  tipo?: string;
  propuesta_analizada: string;
  candidato: string;
  fiscal: Dimension;
  politica: Dimension;
  administrativa: Dimension;
  judicial: Dimension;
  veredicto_global: Veredicto;
  resumen_ejecutivo: string;
  advertencias: string[];
  fecha_analisis: string;
}

// ─── Paleta por veredicto ────────────────────────────────────────────────────
const V: Record<Veredicto, { label: string; color: string; bg: string }> = {
  viable:       { label: 'VIABLE',       color: '#3FB950', bg: 'rgba(63,185,80,0.12)' },
  condicionada: { label: 'CONDICIONADA', color: '#F0A020', bg: 'rgba(240,160,32,0.12)' },
  inviable:     { label: 'INVIABLE',     color: '#F85149', bg: 'rgba(248,81,73,0.12)' },
  sin_datos:    { label: 'SIN DATOS',    color: '#8A8A9A', bg: 'rgba(138,138,154,0.12)' },
};

function Badge({ v }: { v: Veredicto }) {
  const s = V[v];
  return (
    <span style={{
      fontFamily: 'var(--pixel)', fontSize: '6px', letterSpacing: '0.5px',
      color: s.color, background: s.bg, border: `1px solid ${s.color}`,
      padding: '4px 6px', whiteSpace: 'nowrap',
    }}>{s.label}</span>
  );
}

function DimRow({ icon, label, dim }: { icon: string; label: string; dim: Dimension }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ borderTop: '1px solid #2A2A42' }}>
      <button onClick={() => setOpen(o => !o)} style={{
        all: 'unset', cursor: 'pointer', display: 'flex', alignItems: 'center',
        gap: 8, width: '100%', boxSizing: 'border-box', padding: '10px 0',
      }}>
        <span style={{ fontSize: '14px' }}>{icon}</span>
        <span style={{ flex: 1, fontFamily: 'var(--pixel)', fontSize: '7px', color: '#C8C8D4', letterSpacing: '0.5px' }}>{label}</span>
        <Badge v={dim.veredicto} />
        <span style={{ color: '#6A6A7A', fontSize: '10px' }}>{open ? '▲' : '▼'}</span>
      </button>
      {open && (
        <div style={{ padding: '0 0 12px 22px' }}>
          <p style={{ fontSize: '12px', lineHeight: 1.7, color: '#A8A8B8', marginBottom: dim.condiciones ? 8 : 0 }}>
            {dim.justificacion}
          </p>
          {dim.condiciones && dim.condiciones.length > 0 && (
            <div style={{ marginBottom: 6 }}>
              <div style={{ fontFamily: 'var(--pixel)', fontSize: '6px', color: '#F0A020', marginBottom: 4 }}>CONDICIONES</div>
              {dim.condiciones.map((c, i) => (
                <div key={i} style={{ fontSize: '11px', color: '#A8A8B8', paddingLeft: 10, marginBottom: 2 }}>▸ {c}</div>
              ))}
            </div>
          )}
          {dim.fuentes_citadas.length > 0 && (
            <div style={{ fontSize: '10px', color: '#6A6A7A' }}>Fuentes: {dim.fuentes_citadas.join(' · ')}</div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ViabilidadCard({ data }: { data: ViabilidadData }) {
  const [advOpen, setAdvOpen] = useState(false);
  const g = V[data.veredicto_global];
  return (
    <div style={{ background: '#151525', border: '1px solid #2A2A42', borderLeft: `3px solid ${g.color}`, padding: '14px 16px' }}>
      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10, flexWrap: 'wrap' }}>
        <span style={{ fontFamily: 'var(--pixel)', fontSize: '7px', color: '#8A8A9A', letterSpacing: '0.5px' }}>VIABILIDAD</span>
        <span style={{ fontSize: '11px', color: '#C8C8D4' }}>· {data.candidato}</span>
        <span style={{ flex: 1 }} />
        <Badge v={data.veredicto_global} />
      </div>

      {/* Propuesta analizada */}
      <div style={{ fontSize: '12px', color: '#8A8A9A', fontStyle: 'italic', marginBottom: 10 }}>
        “{data.propuesta_analizada}”
      </div>

      {/* Resumen ejecutivo (siempre visible) */}
      <p style={{ fontSize: '13px', lineHeight: 1.8, color: '#C8C8D4', marginBottom: 8 }}>{data.resumen_ejecutivo}</p>

      {/* Las 4 dimensiones */}
      <div>
        <DimRow icon="💰" label="FISCAL" dim={data.fiscal} />
        <DimRow icon="🏛️" label="POLÍTICA" dim={data.politica} />
        <DimRow icon="⚙️" label="ADMINISTRATIVA" dim={data.administrativa} />
        <DimRow icon="⚖️" label="JUDICIAL" dim={data.judicial} />
      </div>

      {/* Advertencias (footer colapsable) */}
      {data.advertencias.length > 0 && (
        <div style={{ borderTop: '1px solid #2A2A42', marginTop: 6, paddingTop: 8 }}>
          <button onClick={() => setAdvOpen(o => !o)} style={{
            all: 'unset', cursor: 'pointer', fontFamily: 'var(--pixel)', fontSize: '6px', color: '#6A6A7A',
          }}>
            ⚠ ADVERTENCIAS ({data.advertencias.length}) {advOpen ? '▲' : '▼'}
          </button>
          {advOpen && (
            <ul style={{ margin: '8px 0 0', paddingLeft: 16 }}>
              {data.advertencias.map((a, i) => (
                <li key={i} style={{ fontSize: '11px', color: '#8A8A9A', marginBottom: 3, lineHeight: 1.5 }}>{a}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Fecha */}
      <div style={{ marginTop: 8, fontSize: '9px', color: '#5A5A6A', textAlign: 'right' }}>
        Análisis: {data.fecha_analisis}
      </div>
    </div>
  );
}
