import React from 'react';
import { Timer } from 'lucide-react';
import type { DowntimeCause } from '../types';

interface DowntimeParetoCardProps {
  causes: DowntimeCause[];
  totalDowntimeMin: number | null;
}

export const DowntimeParetoCard: React.FC<DowntimeParetoCardProps> = ({ causes, totalDowntimeMin }) => {
  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Timer size={18} color="var(--amber)" />
          <span>3. Duruş ve Arıza Analizi (Pareto)</span>
        </h3>
        <span className="num-font" style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          Toplam: <strong>{totalDowntimeMin ? Math.round(totalDowntimeMin) : 0} dk</strong>
        </span>
      </div>

      {causes && causes.length > 0 ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          {causes.slice(0, 5).map((cause, idx) => {
            const pct = cause.percentage_of_total || 0;
            return (
              <div key={idx} style={{ background: 'var(--bg-subtle)', padding: '0.65rem 0.85rem', borderRadius: '8px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.3rem', fontSize: '0.82rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <span style={{ color: 'var(--text-dim)', fontWeight: 600 }}>#{idx + 1}</span>
                    <strong style={{ color: 'var(--text-main)' }}>{cause.reason}</strong>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span className="num-font" style={{ color: 'var(--amber)', fontWeight: 700 }}>
                      {Math.round(cause.total_duration_min)} dk
                    </span>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>
                      (%{pct})
                    </span>
                  </div>
                </div>

                {/* Görsel Yüzde Çubuğu */}
                <div style={{ height: '5px', background: 'var(--bg-card)', borderRadius: '3px', overflow: 'hidden' }}>
                  <div style={{ width: `${Math.min(pct, 100)}%`, height: '100%', background: 'var(--amber)', borderRadius: '3px' }}></div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.35rem', fontSize: '0.72rem', color: 'var(--text-dim)' }}>
                  <span>Kategori: {cause.category}</span>
                  <span>Frekans: {cause.frequency} kez</span>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
          Kayıtlı duruş verisi bulunmamaktadır.
        </p>
      )}
    </div>
  );
};
