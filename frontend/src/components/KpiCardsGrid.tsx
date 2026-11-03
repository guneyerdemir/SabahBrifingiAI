import React from 'react';

interface KpiCardsGridProps {
  attainmentPct: number | null;
  plannedQty: number | null;
  actualQty: number | null;
  scrapPct: number | null;
  scrapQty: number | null;
  downtimeMin: number | null;
  unplannedDowntimeMin?: number | null;
  otifPct: number | null;
}

export const KpiCardsGrid: React.FC<KpiCardsGridProps> = ({
  attainmentPct,
  plannedQty,
  actualQty,
  scrapPct,
  scrapQty,
  downtimeMin,
  unplannedDowntimeMin,
  otifPct
}) => {
  // Attainment Renk ve Durum
  let attColor = 'var(--emerald)';
  let attBadge = <span className="badge badge-success">Hedefe Uygun</span>;
  if (attainmentPct === null) {
    attColor = 'var(--text-muted)';
    attBadge = <span className="badge badge-info">Veri Yok</span>;
  } else if (attainmentPct < 85) {
    attColor = 'var(--rose)';
    attBadge = <span className="badge badge-critical">Kritik Sapma</span>;
  } else if (attainmentPct < 95) {
    attColor = 'var(--amber)';
    attBadge = <span className="badge badge-warning">Hedef Altı</span>;
  }

  // Fire Renk ve Durum
  let scrColor = 'var(--emerald)';
  let scrBadge = <span className="badge badge-success">Normal</span>;
  if (scrapPct === null) {
    scrColor = 'var(--text-muted)';
    scrBadge = <span className="badge badge-info">Veri Yok</span>;
  } else if (scrapPct > 3.5) {
    scrColor = 'var(--rose)';
    scrBadge = <span className="badge badge-critical">Kritik Fire</span>;
  } else if (scrapPct > 2.5) {
    scrColor = 'var(--amber)';
    scrBadge = <span className="badge badge-warning">Tolerans Sınırı</span>;
  }

  // Duruş Durum
  let downColor = 'var(--primary)';
  let downBadge = <span className="badge badge-info">Planlı/Plansız</span>;
  if ((downtimeMin || 0) > 60) {
    downColor = 'var(--rose)';
    downBadge = <span className="badge badge-critical">Aşırı Duruş</span>;
  }

  // OTIF Durum
  let otifColor = 'var(--emerald)';
  let otifBadge = <span className="badge badge-success">Zamanında</span>;
  if (otifPct === null) {
    otifBadge = <span className="badge badge-info">Termin Yok</span>;
  } else if (otifPct < 90) {
    otifColor = 'var(--rose)';
    otifBadge = <span className="badge badge-critical">Gecikme Var</span>;
  }

  return (
    <div className="grid-kpi">
      {/* 1. Üretim Gerçekleşmesi */}
      <div className="glass-card" style={{ borderLeft: `4px solid ${attColor}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontWeight: 600 }}>HEDEF GERÇEKLEŞME</span>
          {attBadge}
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', marginBottom: '0.4rem' }}>
          <span className="num-font" style={{ fontSize: '1.9rem', fontWeight: 800, color: attColor }}>
            {attainmentPct !== null ? `%${attainmentPct}` : '—'}
          </span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>hedef: %100</span>
        </div>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', justifyContent: 'space-between' }}>
          <span>Gerçekleşen: <strong className="num-font" style={{ color: 'var(--text-main)' }}>{actualQty ? actualQty.toLocaleString('tr-TR') : '—'}</strong></span>
          <span>Plan: <strong className="num-font">{plannedQty ? plannedQty.toLocaleString('tr-TR') : '—'}</strong></span>
        </div>
      </div>

      {/* 2. Fire / Iskarta */}
      <div className="glass-card" style={{ borderLeft: `4px solid ${scrColor}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontWeight: 600 }}>FİRE / ISKARTA</span>
          {scrBadge}
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', marginBottom: '0.4rem' }}>
          <span className="num-font" style={{ fontSize: '1.9rem', fontWeight: 800, color: scrColor }}>
            {scrapPct !== null ? `%${scrapPct}` : '—'}
          </span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>hedef: &lt;%2.5</span>
        </div>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          <span>Toplam Fire: <strong className="num-font" style={{ color: scrColor }}>{scrapQty ? scrapQty.toLocaleString('tr-TR') : '0'} adet</strong></span>
        </div>
      </div>

      {/* 3. Duruş Süresi */}
      <div className="glass-card" style={{ borderLeft: `4px solid ${downColor}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontWeight: 600 }}>TOPLAM DURUŞ</span>
          {downBadge}
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', marginBottom: '0.4rem' }}>
          <span className="num-font" style={{ fontSize: '1.9rem', fontWeight: 800, color: 'var(--text-main)' }}>
            {downtimeMin !== null ? Math.round(downtimeMin) : 0}
          </span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>dakika</span>
        </div>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          <span>Plansız Arıza: <strong className="num-font" style={{ color: 'var(--amber)' }}>{unplannedDowntimeMin !== undefined && unplannedDowntimeMin !== null ? Math.round(unplannedDowntimeMin) : 0} dk</strong></span>
        </div>
      </div>

      {/* 4. Sipariş OTIF */}
      <div className="glass-card" style={{ borderLeft: `4px solid ${otifColor}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.5rem' }}>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', fontWeight: 600 }}>ZAMANINDA SEVKİYAT</span>
          {otifBadge}
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.5rem', marginBottom: '0.4rem' }}>
          <span className="num-font" style={{ fontSize: '1.9rem', fontWeight: 800, color: otifColor }}>
            {otifPct !== null ? `%${otifPct}` : '—'}
          </span>
          <span style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>OTIF</span>
        </div>
        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          <span>Vadesi gelen sipariş başarısı</span>
        </div>
      </div>
    </div>
  );
};
