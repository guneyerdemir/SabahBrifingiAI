import React from 'react';
import { ListChecks, UserCheck, CheckSquare2 } from 'lucide-react';
import type { ActionItem } from '../types';

interface PrioritiesSectionProps {
  priorities: ActionItem[];
}

export const PrioritiesSection: React.FC<PrioritiesSectionProps> = ({ priorities }) => {
  if (!priorities || priorities.length === 0) {
    return null;
  }

  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
      <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <ListChecks size={18} color="var(--primary)" />
        <span>Bugünün Öncelikli Aksiyonları (Yönetim Takip Listesi)</span>
      </h3>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
        {priorities.map((item, idx) => {
          let pBadge = <span className="badge badge-info">P3 Normal</span>;
          if (item.priority === 'P1_URGENT') {
            pBadge = <span className="badge badge-critical">P1 Acil</span>;
          } else if (item.priority === 'P2_HIGH') {
            pBadge = <span className="badge badge-warning">P2 Yüksek</span>;
          }

          return (
            <div
              key={idx}
              style={{
                background: 'var(--bg-subtle)',
                border: '1px solid var(--border-light)',
                padding: '0.85rem 1rem',
                borderRadius: '8px',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.4rem'
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <span style={{ 
                    width: '22px', 
                    height: '22px', 
                    borderRadius: '50%', 
                    background: 'var(--border)', 
                    display: 'flex', 
                    alignItems: 'center', 
                    justifyContent: 'center', 
                    fontSize: '0.75rem', 
                    fontWeight: 700 
                  }}>
                    {idx + 1}
                  </span>
                  <strong style={{ fontSize: '0.92rem', color: 'var(--text-main)' }}>{item.title}</strong>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  {pBadge}
                  <span className="badge badge-info" style={{ background: 'rgba(56, 189, 248, 0.1)', color: 'var(--primary)', borderColor: 'rgba(56, 189, 248, 0.3)' }}>
                    <UserCheck size={12} /> {item.assigned_role}
                  </span>
                </div>
              </div>

              <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', lineHeight: 1.45, paddingLeft: '1.9rem' }}>
                {item.description}
              </p>

              {item.verification_method && (
                <div style={{ fontSize: '0.78rem', color: 'var(--text-dim)', paddingLeft: '1.9rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  <CheckSquare2 size={13} color="var(--emerald)" />
                  <span><strong>Doğrulama:</strong> {item.verification_method}</span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
