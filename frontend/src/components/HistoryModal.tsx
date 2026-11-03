import React, { useEffect, useState } from 'react';
import { X, History, FileDown, Eye, Calendar } from 'lucide-react';
import { fetchReportHistory, getReportPdfUrl } from '../services/api';
import type { ReportSummary } from '../types';

interface HistoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectDate: (date: string) => void;
}

export const HistoryModal: React.FC<HistoryModalProps> = ({ isOpen, onClose, onSelectDate }) => {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (isOpen) {
      loadHistory();
    }
  }, [isOpen]);

  const loadHistory = async () => {
    setIsLoading(true);
    try {
      const data = await fetchReportHistory();
      setReports(data);
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  if (!isOpen) return null;

  return (
    <div style={{
      position: 'fixed',
      top: 0,
      left: 0,
      width: '100vw',
      height: '100vh',
      background: 'rgba(0, 0, 0, 0.75)',
      backdropFilter: 'blur(5px)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 1000,
      padding: '1.5rem'
    }}>
      <div className="glass-card" style={{ width: '100%', maxWidth: '780px', maxHeight: '85vh', overflowY: 'auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem' }}>
          <h2 style={{ fontSize: '1.2rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <History size={20} color="var(--primary)" />
            <span>Geçmiş Sabah Brifingleri Arşivi</span>
          </h2>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <X size={20} />
          </button>
        </div>

        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-muted)' }}>
            Rapor arşivi yükleniyor...
          </div>
        ) : reports.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-muted)' }}>
            Henüz kaydedilmiş bir geçmiş rapor bulunmuyor.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
            {reports.map((r) => (
              <div
                key={r.id}
                style={{
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border)',
                  padding: '0.85rem 1rem',
                  borderRadius: '8px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '0.75rem'
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.25rem' }}>
                    <Calendar size={15} color="var(--primary)" />
                    <strong style={{ fontSize: '0.92rem' }}>{r.report_date}</strong>
                    <span style={{ fontSize: '0.75rem', color: 'var(--text-dim)' }}>
                      ({r.title})
                    </span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                    <span>Gerçekleşme: <strong className="num-font" style={{ color: (r.overall_attainment_pct || 0) < 85 ? 'var(--rose)' : 'var(--text-main)' }}>%{r.overall_attainment_pct ?? '—'}</strong></span>
                    <span>Fire: <strong className="num-font">%{r.overall_scrap_pct ?? '—'}</strong></span>
                    {r.critical_alerts_count > 0 && (
                      <span className="badge badge-critical" style={{ fontSize: '0.7rem' }}>
                        {r.critical_alerts_count} Kritik Uyarı
                      </span>
                    )}
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <button
                    className="btn btn-secondary"
                    style={{ padding: '0.35rem 0.65rem', fontSize: '0.8rem' }}
                    onClick={() => {
                      onSelectDate(r.report_date);
                      onClose();
                    }}
                  >
                    <Eye size={14} />
                    <span>Görüntüle</span>
                  </button>
                  <a
                    href={getReportPdfUrl(r.id)}
                    download
                    className="btn btn-secondary"
                    style={{ padding: '0.35rem 0.65rem', fontSize: '0.8rem', textDecoration: 'none' }}
                  >
                    <FileDown size={14} />
                    <span>PDF</span>
                  </a>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
