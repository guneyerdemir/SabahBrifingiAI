import React from 'react';
import { Truck } from 'lucide-react';
import type { OrderRisk } from '../types';

interface OrderRiskTableProps {
  orders: OrderRisk[];
}

export const OrderRiskTable: React.FC<OrderRiskTableProps> = ({ orders }) => {
  if (!orders || orders.length === 0) {
    return (
      <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Truck size={18} color="var(--emerald)" />
          <span>4. Sipariş ve Sevkiyat Riskleri</span>
        </h3>
        <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)' }}>
          Gecikmiş veya bugün vadesi gelen riskli sipariş bulunmuyor.
        </p>
      </div>
    );
  }

  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem' }}>
      <h3 style={{ fontSize: '1rem', fontWeight: 700, marginBottom: '0.85rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <Truck size={18} color="var(--rose)" />
        <span>4. Sipariş ve Sevkiyat Riskleri ({orders.length})</span>
      </h3>

      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'left', color: 'var(--text-muted)' }}>
              <th style={{ padding: '0.6rem 0.75rem' }}>Sipariş No</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Müşteri</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Termin</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Miktar (Sevk / Toplam)</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Risk Seviyesi</th>
              <th style={{ padding: '0.6rem 0.75rem' }}>Risk Gerekçesi</th>
            </tr>
          </thead>
          <tbody>
            {orders.map((ord, idx) => {
              let badge = <span className="badge badge-info">Yaklaşan</span>;
              if (ord.risk_level === 'CRITICAL') {
                badge = <span className="badge badge-critical">{ord.delay_days} Gün Gecikme</span>;
              } else if (ord.risk_level === 'WARNING') {
                badge = <span className="badge badge-warning">Bugün Termin</span>;
              }

              return (
                <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                  <td style={{ padding: '0.6rem 0.75rem', fontWeight: 600 }}>{ord.order_no}</td>
                  <td style={{ padding: '0.6rem 0.75rem', color: 'var(--text-main)' }}>{ord.customer_name || '—'}</td>
                  <td className="num-font" style={{ padding: '0.6rem 0.75rem', color: 'var(--text-muted)' }}>
                    {ord.planned_delivery_date}
                  </td>
                  <td className="num-font" style={{ padding: '0.6rem 0.75rem' }}>
                    <strong>{ord.delivered_qty.toLocaleString('tr-TR')}</strong> / {ord.order_qty.toLocaleString('tr-TR')}
                  </td>
                  <td style={{ padding: '0.6rem 0.75rem' }}>{badge}</td>
                  <td style={{ padding: '0.6rem 0.75rem', color: 'var(--text-muted)', fontSize: '0.78rem' }}>
                    {ord.risk_reason}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
