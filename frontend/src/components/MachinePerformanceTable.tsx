import React from 'react';
import { Cpu } from 'lucide-react';
import type { MachinePerformance, ShiftPerformance } from '../types';

interface MachinePerformanceTableProps {
  machines: MachinePerformance[];
  shifts: ShiftPerformance[];
}

export const MachinePerformanceTable: React.FC<MachinePerformanceTableProps> = ({ machines, shifts }) => {
  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
      <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <Cpu size={18} color="var(--primary)" />
        <span>2. Makine ve Hat Bazında Üretim Performansı</span>
      </h3>

      {/* Makine Tablosu */}
      <div style={{ overflowX: 'auto', marginBottom: '1.25rem' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-muted)' }}>
              <th style={{ padding: '0.6rem 0.75rem' }}>Makine / Tezgâh</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Planlanan</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Gerçekleşen</th>
              <th style={{ padding: '0.6rem 0.75rem', width: '25%' }}>Gerçekleşme Oranı</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Fire (%)</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Durum</th>
            </tr>
          </thead>
          <tbody>
            {machines && machines.length > 0 ? (
              machines.map((m, idx) => {
                const att = m.attainment_pct ?? 0;
                let barColor = 'var(--emerald)';
                let badge = <span className="badge badge-success">Normal</span>;
                if (m.attainment_pct === null) {
                  badge = <span className="badge badge-info">Tanımsız</span>;
                  barColor = 'var(--text-dim)';
                } else if (att < 75) {
                  badge = <span className="badge badge-critical">Kritik</span>;
                  barColor = 'var(--rose)';
                } else if (att < 90) {
                  badge = <span className="badge badge-warning">Hedef Altı</span>;
                  barColor = 'var(--amber)';
                }

                return (
                  <tr key={idx} style={{ borderBottom: '1px solid var(--border)', transition: 'background 0.15s' }}>
                    <td style={{ padding: '0.6rem 0.75rem', fontWeight: 600 }}>{m.machine_code}</td>
                    <td className="num-font" style={{ padding: '0.6rem 0.75rem', color: 'var(--text-muted)' }}>
                      {m.planned_qty ? m.planned_qty.toLocaleString('tr-TR') : '—'}
                    </td>
                    <td className="num-font" style={{ padding: '0.6rem 0.75rem', fontWeight: 600 }}>
                      {m.actual_qty ? m.actual_qty.toLocaleString('tr-TR') : '—'}
                    </td>
                    <td style={{ padding: '0.6rem 0.75rem' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <div style={{ flex: 1, height: '6px', background: 'var(--bg-subtle)', borderRadius: '3px', overflow: 'hidden' }}>
                          <div style={{ width: `${Math.min(att, 100)}%`, height: '100%', background: barColor, borderRadius: '3px' }}></div>
                        </div>
                        <span className="num-font" style={{ fontSize: '0.78rem', minWidth: '42px', textAlign: 'right' }}>
                          {m.attainment_pct !== null ? `%${m.attainment_pct}` : '—'}
                        </span>
                      </div>
                    </td>
                    <td className="num-font" style={{ padding: '0.6rem 0.75rem', color: (m.scrap_pct || 0) > 3.5 ? 'var(--rose)' : 'var(--text-muted)' }}>
                      {m.scrap_pct !== null ? `%${m.scrap_pct}` : '—'}
                    </td>
                    <td style={{ padding: '0.6rem 0.75rem' }}>{badge}</td>
                  </tr>
                );
              })
            ) : (
              <tr>
                <td colSpan={6} style={{ padding: '1rem', textAlign: 'center', color: 'var(--text-muted)' }}>
                  Makine kırılım verisi bulunmuyor.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Vardiya Karşılaştırması */}
      {shifts && shifts.length > 0 && (
        <div>
          <h4 style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '0.5rem' }}>
            Vardiya Dağılımı
          </h4>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '0.75rem' }}>
            {shifts.map((s, idx) => (
              <div key={idx} style={{ background: 'var(--bg-subtle)', padding: '0.65rem 0.85rem', borderRadius: '8px', border: '1px solid var(--border)' }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 600, marginBottom: '0.2rem' }}>{s.shift}</div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem' }}>
                  <span style={{ color: 'var(--text-dim)' }}>Gerçekleşme:</span>
                  <strong className="num-font" style={{ color: (s.attainment_pct || 0) < 85 ? 'var(--rose)' : 'var(--text-main)' }}>
                    {s.attainment_pct !== null ? `%${s.attainment_pct}` : '—'}
                  </strong>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem' }}>
                  <span style={{ color: 'var(--text-dim)' }}>Fire:</span>
                  <span className="num-font">{s.scrap_pct !== null ? `%${s.scrap_pct}` : '—'}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
