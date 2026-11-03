import React from 'react';
import { AlertTriangle, AlertCircle, Info, ShieldAlert } from 'lucide-react';
import type { AlertItem } from '../types';

interface AlertsSectionProps {
  alerts: AlertItem[];
}

export const AlertsSection: React.FC<AlertsSectionProps> = ({ alerts }) => {
  if (!alerts || alerts.length === 0) {
    return (
      <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <ShieldAlert size={18} color="var(--emerald)" />
          <span>Kritik Sapma ve Uyarılar</span>
        </h3>
        <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
          Tebrikler, dünkü üretimde belirlenen kritik eşikleri aşan herhangi bir sapma tespit edilmedi.
        </p>
      </div>
    );
  }

  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <ShieldAlert size={18} color="var(--rose)" />
          <span>Kritik Sapma ve Uyarılar ({alerts.length})</span>
        </h3>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
        {alerts.map((alert, idx) => {
          let badgeClass = 'badge badge-info';
          let borderLeft = 'var(--blue)';
          let IconComponent = Info;

          if (alert.severity === 'CRITICAL') {
            badgeClass = 'badge badge-critical';
            borderLeft = 'var(--rose)';
            IconComponent = AlertTriangle;
          } else if (alert.severity === 'WARNING') {
            badgeClass = 'badge badge-warning';
            borderLeft = 'var(--amber)';
            IconComponent = AlertCircle;
          }

          return (
            <div
              key={idx}
              style={{
                background: 'var(--bg-subtle)',
                borderLeft: `3px solid ${borderLeft}`,
                padding: '0.75rem 1rem',
                borderRadius: '8px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                gap: '1rem',
                flexWrap: 'wrap'
              }}
            >
              <div style={{ flex: 1 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem' }}>
                  <IconComponent size={16} color={borderLeft} />
                  <strong style={{ fontSize: '0.9rem' }}>{alert.title}</strong>
                </div>
                <p style={{ fontSize: '0.83rem', color: 'var(--text-muted)', lineHeight: 1.4 }}>
                  {alert.message}
                </p>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span className={badgeClass}>{alert.severity}</span>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-dim)', textTransform: 'uppercase' }}>
                  {alert.category}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
