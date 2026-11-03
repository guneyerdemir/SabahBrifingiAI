import React from 'react';
import { Calendar, Upload, FileDown, History, Settings, Factory, Sparkles } from 'lucide-react';

interface HeaderProps {
  currentDate: string;
  onDateChange: (date: string) => void;
  onOpenUpload: () => void;
  onOpenHistory: () => void;
  onOpenSettings: () => void;
  onOpenShowcase: () => void;
  onDownloadPdf: () => void;
  isPdfLoading?: boolean;
}

export const Header: React.FC<HeaderProps> = ({
  currentDate,
  onDateChange,
  onOpenUpload,
  onOpenHistory,
  onOpenSettings,
  onOpenShowcase,
  onDownloadPdf,
  isPdfLoading
}) => {
  return (
    <header className="glass-card" style={{ marginBottom: '1.5rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '1rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
        <div style={{ width: '42px', height: '42px', borderRadius: '10px', background: 'linear-gradient(135deg, #0284c7 0%, #6366f1 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Factory size={24} color="#ffffff" />
        </div>
        <div>
          <h1 style={{ fontSize: '1.35rem', fontWeight: 800, letterSpacing: '-0.02em', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            Sabah Brifingi <span style={{ color: 'var(--primary)', fontSize: '0.85rem', fontWeight: 600, background: 'var(--primary-glow)', padding: '0.1rem 0.5rem', borderRadius: '6px' }}>AI</span>
          </h1>
          <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Üretim & Operasyon Yönetici Asistanı</p>
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
        {/* Tarih Seçimi */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', background: 'var(--bg-subtle)', padding: '0.35rem 0.75rem', borderRadius: '8px', border: '1px solid var(--border-light)' }}>
          <Calendar size={16} color="var(--primary)" />
          <input
            type="date"
            value={currentDate}
            onChange={(e) => onDateChange(e.target.value)}
            style={{ background: 'transparent', border: 'none', color: 'var(--text-main)', fontSize: '0.85rem', outline: 'none', cursor: 'pointer', fontFamily: 'inherit' }}
          />
        </div>

        {/* Aksiyon Butonları */}
        <button className="btn btn-secondary" onClick={onDownloadPdf} disabled={isPdfLoading} title="PDF Rapor İndir">
          <FileDown size={16} />
          <span>{isPdfLoading ? 'Hazırlanıyor...' : 'PDF İndir'}</span>
        </button>

        <button 
          className="btn btn-secondary" 
          onClick={onOpenShowcase}
          style={{ 
            border: '1px solid rgba(56, 189, 248, 0.4)', 
            background: 'rgba(2, 132, 199, 0.12)', 
            color: '#38bdf8' 
          }} 
          title="Ürün Tanıtımı & Çözüm Vitrini"
        >
          <Sparkles size={16} color="#38bdf8" />
          <span>Tanıtım & Blueprint</span>
        </button>

        <button className="btn btn-secondary" onClick={onOpenHistory} title="Geçmiş Brifingler">
          <History size={16} />
          <span>Geçmiş</span>
        </button>

        <button className="btn btn-secondary" onClick={onOpenSettings} title="Tolerans Ayarları">
          <Settings size={16} />
        </button>

        <button className="btn btn-primary" onClick={onOpenUpload} title="Excel veya CSV Yükle">
          <Upload size={16} />
          <span>Veri Yükle</span>
        </button>
      </div>
    </header>
  );
};
