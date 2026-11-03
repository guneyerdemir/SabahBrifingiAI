import React from 'react';
import { Sparkles, ShieldCheck } from 'lucide-react';

interface ExecutiveSummaryCardProps {
  summaryText: string;
  aiNarrative?: string | null;
  dataQualityScore?: number;
  dataQualityNotes?: string[];
  onGenerateAi?: () => void;
  isAiLoading?: boolean;
}

export const ExecutiveSummaryCard: React.FC<ExecutiveSummaryCardProps> = ({
  summaryText,
  aiNarrative,
  dataQualityScore = 95,
  onGenerateAi,
  isAiLoading
}) => {
  // Satırları ayrıştır
  const lines = summaryText ? summaryText.split('\n').filter(l => l.trim().length > 0) : [];

  return (
    <div className="glass-card" style={{ marginBottom: '1.5rem', background: 'linear-gradient(180deg, rgba(15,23,42,0.95) 0%, rgba(22,32,56,0.85) 100%)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
          <div style={{ width: '8px', height: '24px', background: 'var(--primary)', borderRadius: '4px' }}></div>
          <h2 style={{ fontSize: '1.15rem', fontWeight: 700 }}>1. Yönetici Sabah Brifingi</h2>
          <span className="badge badge-info" style={{ display: 'flex', alignItems: 'center', gap: '0.25rem' }}>
            <ShieldCheck size={12} /> Veri Güven Skoru: %{dataQualityScore}
          </span>
        </div>

        {onGenerateAi && (
          <button 
            className="btn btn-secondary" 
            onClick={onGenerateAi} 
            disabled={isAiLoading}
            style={{ fontSize: '0.8rem', padding: '0.35rem 0.75rem', borderColor: 'rgba(99, 102, 241, 0.4)' }}
          >
            <Sparkles size={14} color="#818cf8" />
            <span>{isAiLoading ? 'Yapay Zekâ Yorumluyor...' : (aiNarrative ? 'AI Yorumunu Güncelle' : 'AI ile Yorumla')}</span>
          </button>
        )}
      </div>

      {/* AI Anlatımı (Eğer varsa) */}
      {aiNarrative && (
        <div style={{ 
          marginBottom: '1rem', 
          padding: '1rem', 
          borderRadius: '10px', 
          background: 'linear-gradient(135deg, rgba(99, 102, 241, 0.1) 0%, rgba(56, 189, 248, 0.08) 100%)',
          border: '1px solid rgba(99, 102, 241, 0.25)' 
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', marginBottom: '0.5rem', color: '#a5b4fc', fontSize: '0.8rem', fontWeight: 700 }}>
            <Sparkles size={14} />
            <span>YAPAY ZEKÂ YÖNETİCİ DEĞERLENDİRMESİ</span>
          </div>
          <p style={{ fontSize: '0.9rem', color: '#e0e7ff', lineHeight: 1.6, whiteSpace: 'pre-line' }}>
            {aiNarrative}
          </p>
        </div>
      )}

      {/* Kural Tabanlı 5 Kritik Madde */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
        {lines.length > 0 ? (
          lines.map((line, idx) => (
            <div 
              key={idx} 
              style={{ 
                display: 'flex', 
                alignItems: 'flex-start', 
                gap: '0.65rem', 
                padding: '0.65rem 0.85rem', 
                borderRadius: '8px', 
                background: 'var(--bg-subtle)',
                fontSize: '0.88rem',
                lineHeight: 1.45
              }}
            >
              <div style={{ flex: 1 }}>{line}</div>
            </div>
          ))
        ) : (
          <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem', padding: '0.5rem 0' }}>
            Henüz oluşturulmuş bir brifing bulunamadı. Lütfen veri yükleyin.
          </div>
        )}
      </div>
    </div>
  );
};
