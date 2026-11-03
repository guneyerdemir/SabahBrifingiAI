import React, { useState } from 'react';
import { 
  X, Sparkles, TrendingUp, ShieldCheck, Database, Clock, 
  CheckCircle2, DollarSign, ChevronRight, ChevronLeft, Factory,
  Award, HelpCircle, Layers
} from 'lucide-react';

interface ShowcaseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenUpload: () => void;
}

type ShowcaseTab = 'pitch' | 'roi' | 'poc' | 'faq';

export const ShowcaseModal: React.FC<ShowcaseModalProps> = ({ isOpen, onClose, onOpenUpload }) => {
  const [activeTab, setActiveTab] = useState<ShowcaseTab>('pitch');
  const [currentSlide, setCurrentSlide] = useState(0);

  // ROI Calculator State
  const [machineCount, setMachineCount] = useState<number>(12);
  const [engineerRate, setEngineerRate] = useState<number>(450); // TL / saat
  const [scrapCostPerPiece, setScrapCostPerPiece] = useState<number>(30); // TL / parça
  const [monthlyOutputPieces, setMonthlyOutputPieces] = useState<number>(80000);

  if (!isOpen) return null;

  // Pitch Deck Slaytları
  const slides = [
    {
      badge: "YÖNETİCİ ÖZETİ",
      title: "Sabah Brifingi AI — İmalat Sanayii Yönetici Asistanı",
      subtitle: "30-150 Çalışanlı KOBİ Fabrikaları İçin Yerel ve Deterministik Zekâ",
      content: (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <p style={{ fontSize: '1rem', color: '#cbd5e1', lineHeight: 1.6 }}>
            Her sabah <strong>07:00'de</strong>; fabrikanızda henüz hiç kimse masasına oturmadan, dünün tüm üretim gerçekleri, kritik sapmaları ve günün öncelikli aksiyonları masanızda hazır.
          </p>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1rem', marginTop: '0.5rem' }}>
            <div style={{ background: 'rgba(2, 132, 199, 0.1)', border: '1px solid rgba(2, 132, 199, 0.3)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#38bdf8' }}>%100</div>
              <div style={{ fontSize: '0.8rem', color: '#94a3b8', marginTop: '0.25rem' }}>Yerel Veri Egemenliği (Sıfır Bulut Sızıntısı)</div>
            </div>
            <div style={{ background: 'rgba(16, 185, 129, 0.1)', border: '1px solid rgba(16, 185, 129, 0.3)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#34d399' }}>0 Dk</div>
              <div style={{ fontSize: '0.8rem', color: '#94a3b8', marginTop: '0.25rem' }}>Rapor Hazırlama Süresi (Tam Otomatik)</div>
            </div>
            <div style={{ background: 'rgba(245, 158, 11, 0.1)', border: '1px solid rgba(245, 158, 11, 0.3)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#fbbf24' }}>1.5 Ay</div>
              <div style={{ fontSize: '0.8rem', color: '#94a3b8', marginTop: '0.25rem' }}>Ortalama Yatırım Amortisman Süresi</div>
            </div>
          </div>
        </div>
      )
    },
    {
      badge: "SANAYİDEKİ KRİZ",
      title: "Fabrika Patronlarının Her Sabah Karşılaştığı 3 Büyük Darboğaz",
      subtitle: "Geleneksel ERP ve Excel Süreçleri Neden Yetersiz Kalıyor?",
      content: (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '1rem' }}>
          <div style={{ background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.25)', padding: '1.1rem', borderRadius: '8px' }}>
            <div style={{ color: '#f87171', fontWeight: 700, fontSize: '0.95rem', marginBottom: '0.5rem' }}>1. Geciken Raporlar</div>
            <p style={{ fontSize: '0.8rem', color: '#cbd5e1', lineHeight: 1.5 }}>
              Dünün üretim rakamlarını görmek için mühendislerin Excel tablolarını birleştirmesi beklenir. Raporlar öğleden önce masaya gelmez.
            </p>
          </div>
          <div style={{ background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.25)', padding: '1.1rem', borderRadius: '8px' }}>
            <div style={{ color: '#f87171', fontWeight: 700, fontSize: '0.95rem', marginBottom: '0.5rem' }}>2. Görünmeyen Mikro Duruşlar</div>
            <p style={{ fontSize: '0.8rem', color: '#cbd5e1', lineHeight: 1.5 }}>
              Günde 5-10 dakikalık tekrarlayan arızalar kimsenin dikkatini çekmez ancak ayda onlarca saatlik kapasite kaybına dönüşür.
            </p>
          </div>
          <div style={{ background: 'rgba(239, 68, 68, 0.08)', border: '1px solid rgba(239, 68, 68, 0.25)', padding: '1.1rem', borderRadius: '8px' }}>
            <div style={{ color: '#f87171', fontWeight: 700, fontSize: '0.95rem', marginBottom: '0.5rem' }}>3. Sayı Yığını & Sıfır Aksiyon</div>
            <p style={{ fontSize: '0.8rem', color: '#cbd5e1', lineHeight: 1.5 }}>
              ERP ekranları yüzlerce sayı listeler; fakat "Bugün hangi tezgâha acil müdahale edilmeli?" sorusuna yanıt vermez.
            </p>
          </div>
        </div>
      )
    },
    {
      badge: "ÇÖZÜM MİMARİSİ",
      title: "Tek Ekranda 7 Bölümlük Net Teşhis ve Önceliklendirme",
      subtitle: "Karmaşık BI Projelerine ve Aylar Süren Entegrasyonlara Son",
      content: (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '0.85rem' }}>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: 'var(--primary)', fontWeight: 600, fontSize: '0.85rem' }}>1. Yönetici Özeti (İlk 5 Madde)</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Dünün en kritik 5 bulgusunu 60 saniyede net özetler.</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: '#34d399', fontWeight: 600, fontSize: '0.85rem' }}>2. Deterministik KPI Kartları</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Hedef gerçekleşme %, fire %, plansız duruş ve OTIF.</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: '#f87171', fontWeight: 600, fontSize: '0.85rem' }}>3. Kritik Sapma ve Uyarılar</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Toleransı aşan makineler için anlık renk kodlu alarmlar.</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: '#fbbf24', fontWeight: 600, fontSize: '0.85rem' }}>4. Rol Bazlı Öncelikli Aksiyonlar</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Üretim Müdürü, Bakım ve Kalite Şefi için somut görevler.</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: '#a855f7', fontWeight: 600, fontSize: '0.85rem' }}>5. Duruş Pareto Analizi (%80 Kuralı)</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>En çok kayba yol açan ilk 3 duruş nedenini ayıklar.</div>
          </div>
          <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid var(--border)', padding: '0.75rem 1rem', borderRadius: '6px' }}>
            <div style={{ color: '#38bdf8', fontWeight: 600, fontSize: '0.85rem' }}>6. Sevkiyat Riski & A4 PDF Dağıtımı</div>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8' }}>Termini yaklaşan siparişler ve her sabah otomatik PDF e-postası.</div>
          </div>
        </div>
      )
    },
    {
      badge: "GÜVENLİK & VERİ EGEMENLİĞİ",
      title: "Verileriniz Fabrikanızda Kalır: %100 Local-First",
      subtitle: "Sanayicinin Ticari Sırlarını ve Üretim Reçetelerini Koruyan Mimari",
      content: (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', background: 'rgba(16, 185, 129, 0.08)', padding: '0.85rem', borderRadius: '8px', border: '1px solid rgba(16, 185, 129, 0.2)' }}>
            <ShieldCheck size={24} color="#34d399" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <div style={{ fontWeight: 600, color: '#34d399', fontSize: '0.9rem' }}>Sıfır Bulut Bağımlılığı (Zero Cloud Leak)</div>
              <div style={{ fontSize: '0.78rem', color: '#cbd5e1', marginTop: '0.2rem' }}>
                Veriler harici sunuculara veya bulut veritabanlarına gönderilmez. Yerel SQLite mimarisinde şifreli ve fabrika içinde barındırılır.
              </div>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', background: 'rgba(56, 189, 248, 0.08)', padding: '0.85rem', borderRadius: '8px', border: '1px solid rgba(56, 189, 248, 0.2)' }}>
            <Database size={24} color="#38bdf8" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <div style={{ fontWeight: 600, color: '#38bdf8', fontSize: '0.9rem' }}>ERP Salt Okunur (Read-Only) Güvenlik Filtresi</div>
              <div style={{ fontSize: '0.78rem', color: '#cbd5e1', marginTop: '0.2rem' }}>
                ERP sisteminize sadece SELECT yetkisiyle bağlanır. Kod katmanındaki katı güvenlik filtresi hiçbir INSERT, UPDATE veya DELETE sorgusuna izin vermez.
              </div>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem', background: 'rgba(245, 158, 11, 0.08)', padding: '0.85rem', borderRadius: '8px', border: '1px solid rgba(245, 158, 11, 0.2)' }}>
            <Clock size={24} color="#fbbf24" style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <div style={{ fontWeight: 600, color: '#fbbf24', fontSize: '0.9rem' }}>İnternet Kesilse Dahi Çalışan Süreklilik</div>
              <div style={{ fontSize: '0.78rem', color: '#cbd5e1', marginTop: '0.2rem' }}>
                Fabrikanın internet bağlantısı kopsa dahi sabah brifingi üretimi, veri analitiği ve PDF oluşturma %100 çevrimdışı çalışmaya devam eder.
              </div>
            </div>
          </div>
        </div>
      )
    },
    {
      badge: "15 DAKİKADA KURULUM",
      title: "Mevcut ERP ve Excel Tablolarınızla Anında Entegrasyon",
      subtitle: "Logo Tiger/GO, Mikro v15/v16/v17, Netsis veya Excel",
      content: (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '1rem' }}>
            <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontWeight: 700, color: '#f8fafc', fontSize: '0.95rem' }}>Logo Tiger & GO</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.35rem' }}>MS SQL Salt-Okunur Görünümleri ile 15 dakikada bağlantı.</div>
            </div>
            <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontWeight: 700, color: '#f8fafc', fontSize: '0.95rem' }}>Mikro Yazılım</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.35rem' }}>v15/v16/v17 üretim ve sipariş tablolarından anlık çekim.</div>
            </div>
            <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '1rem', borderRadius: '8px', textAlign: 'center' }}>
              <div style={{ fontWeight: 700, color: '#f8fafc', fontSize: '0.95rem' }}>Excel / CSV Sürükle-Bırak</div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '0.35rem' }}>Farklı sütun isimlerini Levenshtein zekâsıyla otomatik eşler.</div>
            </div>
          </div>
          <div style={{ textAlign: 'center', marginTop: '0.5rem' }}>
            <button className="btn btn-primary" onClick={() => { onClose(); onOpenUpload(); }}>
              <Factory size={16} /> <span>Örnek Fabrika Verisiyle Şimdi Test Edin</span>
            </button>
          </div>
        </div>
      )
    }
  ];

  // ROI Calculations
  const monthlyLaborSavings = 24 * (1.0 * engineerRate); // Günde 1 saat mühendis tasarrufu
  const monthlyDowntimeSavings = machineCount * (15 / 60) * 1100 * 24 * 0.25; // Günde makine başı 15 dk duruş önleme
  const monthlyScrapSavings = monthlyOutputPieces * 0.005 * scrapCostPerPiece; // Fire oranında %0.5 düşüş
  const totalMonthlyBenefit = monthlyLaborSavings + monthlyDowntimeSavings + monthlyScrapSavings;

  return (
    <div style={{
      position: 'fixed',
      top: 0,
      left: 0,
      width: '100vw',
      height: '100vh',
      background: 'rgba(0, 0, 0, 0.85)',
      backdropFilter: 'blur(8px)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 1000,
      padding: '1.5rem'
    }}>
      <div className="glass-card" style={{ width: '100%', maxWidth: '880px', maxHeight: '92vh', display: 'flex', flexDirection: 'column' }}>
        
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingBottom: '0.85rem', borderBottom: '1px solid var(--border)' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
            <div style={{ width: '34px', height: '34px', borderRadius: '8px', background: 'linear-gradient(135deg, #0284c7 0%, #6366f1 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Sparkles size={18} color="#ffffff" />
            </div>
            <div>
              <h2 style={{ fontSize: '1.15rem', fontWeight: 800, margin: 0 }}>
                Sabah Brifingi AI — Ürün Tanıtım & Çözüm Vitrini
              </h2>
              <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', margin: 0 }}>
                Fabrika Yönetici Sunumu, Canlı ROI Simülatörü ve Pilot POC Metodolojisi
              </p>
            </div>
          </div>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <X size={20} />
          </button>
        </div>

        {/* Tab Selector */}
        <div style={{ display: 'flex', gap: '0.5rem', margin: '0.85rem 0', borderBottom: '1px solid var(--border)', paddingBottom: '0.5rem' }}>
          <button 
            className={`btn ${activeTab === 'pitch' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.85rem' }}
            onClick={() => setActiveTab('pitch')}
          >
            <Layers size={14} /> Yönetici Sunumu (Pitch Deck)
          </button>
          <button 
            className={`btn ${activeTab === 'roi' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.85rem' }}
            onClick={() => setActiveTab('roi')}
          >
            <TrendingUp size={14} /> Canlı ROI & Tasarruf Hesaplayıcı
          </button>
          <button 
            className={`btn ${activeTab === 'poc' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.85rem' }}
            onClick={() => setActiveTab('poc')}
          >
            <Award size={14} /> 2 Haftalık Pilot Programı
          </button>
          <button 
            className={`btn ${activeTab === 'faq' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.85rem' }}
            onClick={() => setActiveTab('faq')}
          >
            <HelpCircle size={14} /> Patron ve IT SSS
          </button>
        </div>

        {/* Tab Body */}
        <div style={{ flex: 1, overflowY: 'auto', paddingRight: '0.5rem' }}>

          {/* TAB 1: PITCH DECK */}
          {activeTab === 'pitch' && (
            <div style={{ display: 'flex', flexDirection: 'column', height: '100%', justifyContent: 'space-between' }}>
              <div style={{ background: '#070d18', padding: '1.5rem', borderRadius: '10px', border: '1px solid var(--border)', minHeight: '340px' }}>
                <span style={{ fontSize: '0.7rem', fontWeight: 800, color: 'var(--primary)', background: 'var(--primary-glow)', padding: '0.2rem 0.6rem', borderRadius: '4px', textTransform: 'uppercase' }}>
                  {slides[currentSlide].badge} (Slayt {currentSlide + 1} / {slides.length})
                </span>
                <h3 style={{ fontSize: '1.25rem', fontWeight: 800, margin: '0.75rem 0 0.25rem 0', color: '#f8fafc' }}>
                  {slides[currentSlide].title}
                </h3>
                <p style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginBottom: '1.25rem' }}>
                  {slides[currentSlide].subtitle}
                </p>
                <div>
                  {slides[currentSlide].content}
                </div>
              </div>

              {/* Navigation Controls */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1rem' }}>
                <button 
                  className="btn btn-secondary" 
                  disabled={currentSlide === 0}
                  onClick={() => setCurrentSlide(prev => prev - 1)}
                  style={{ fontSize: '0.8rem' }}
                >
                  <ChevronLeft size={16} /> Önceki Slayt
                </button>
                <div style={{ display: 'flex', gap: '0.4rem' }}>
                  {slides.map((_, idx) => (
                    <div
                      key={idx}
                      onClick={() => setCurrentSlide(idx)}
                      style={{
                        width: '28px',
                        height: '6px',
                        borderRadius: '3px',
                        background: currentSlide === idx ? 'var(--primary)' : 'rgba(255,255,255,0.15)',
                        cursor: 'pointer'
                      }}
                    />
                  ))}
                </div>
                <button 
                  className="btn btn-secondary" 
                  disabled={currentSlide === slides.length - 1}
                  onClick={() => setCurrentSlide(prev => prev + 1)}
                  style={{ fontSize: '0.8rem' }}
                >
                  Sonraki Slayt <ChevronRight size={16} />
                </button>
              </div>
            </div>
          )}

          {/* TAB 2: LIVE ROI CALCULATOR */}
          {activeTab === 'roi' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div style={{ background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', padding: '0.85rem', borderRadius: '8px' }}>
                <div style={{ fontWeight: 700, color: '#38bdf8', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <DollarSign size={18} />
                  <span>Fabrikanıza Özel Ekonomik Geri Dönüş Simülatörü</span>
                </div>
                <p style={{ fontSize: '0.75rem', color: '#cbd5e1', margin: '0.25rem 0 0 0' }}>
                  Fabrika parametrelerinizi girin; Sabah Brifingi AI'ın sağlayacağı net aylık mühendislik süresi, plansız duruş ve fire kazancını anında görün.
                </p>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                    Aktif Makine / Tezgâh Sayısı: <strong>{machineCount} adet</strong>
                  </label>
                  <input
                    type="range"
                    min="4"
                    max="50"
                    step="1"
                    value={machineCount}
                    onChange={(e) => setMachineCount(parseInt(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                    Mühendis / Şef Saatlik Maliyeti: <strong>{engineerRate} TL / saat</strong>
                  </label>
                  <input
                    type="range"
                    min="250"
                    max="1000"
                    step="25"
                    value={engineerRate}
                    onChange={(e) => setEngineerRate(parseInt(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                    Ortalama Parça Başı Hurda/Fire Maliyeti: <strong>{scrapCostPerPiece} TL</strong>
                  </label>
                  <input
                    type="range"
                    min="5"
                    max="150"
                    step="5"
                    value={scrapCostPerPiece}
                    onChange={(e) => setScrapCostPerPiece(parseInt(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>
                    Aylık Toplam Üretim Adedi: <strong>{monthlyOutputPieces.toLocaleString('tr-TR')} adet</strong>
                  </label>
                  <input
                    type="range"
                    min="10000"
                    max="300000"
                    step="5000"
                    value={monthlyOutputPieces}
                    onChange={(e) => setMonthlyOutputPieces(parseInt(e.target.value))}
                    style={{ width: '100%' }}
                  />
                </div>
              </div>

              {/* ROI Summary Results */}
              <div style={{ background: '#0b1120', border: '1px solid var(--border)', borderRadius: '8px', padding: '1rem' }}>
                <h4 style={{ fontSize: '0.9rem', fontWeight: 700, color: 'var(--text-main)', marginBottom: '0.75rem' }}>
                  Tahmini Aylık Tasarruf ve Katma Değer Kırılımı
                </h4>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.75rem' }}>
                  <div style={{ background: 'rgba(255,255,255,0.02)', padding: '0.75rem', borderRadius: '6px', textAlign: 'center' }}>
                    <div style={{ fontSize: '0.72rem', color: '#94a3b8' }}>Rapor Hazırlama İşçiliği</div>
                    <div style={{ fontSize: '1.1rem', fontWeight: 700, color: '#38bdf8', marginTop: '0.25rem' }}>
                      {monthlyLaborSavings.toLocaleString('tr-TR', { maximumFractionDigits: 0 })} TL
                    </div>
                  </div>
                  <div style={{ background: 'rgba(255,255,255,0.02)', padding: '0.75rem', borderRadius: '6px', textAlign: 'center' }}>
                    <div style={{ fontSize: '0.72rem', color: '#94a3b8' }}>Duruş Önleme Kazancı</div>
                    <div style={{ fontSize: '1.1rem', fontWeight: 700, color: '#34d399', marginTop: '0.25rem' }}>
                      {monthlyDowntimeSavings.toLocaleString('tr-TR', { maximumFractionDigits: 0 })} TL
                    </div>
                  </div>
                  <div style={{ background: 'rgba(255,255,255,0.02)', padding: '0.75rem', borderRadius: '6px', textAlign: 'center' }}>
                    <div style={{ fontSize: '0.72rem', color: '#94a3b8' }}>Fire Azaltma Tasarrufu</div>
                    <div style={{ fontSize: '1.1rem', fontWeight: 700, color: '#fbbf24', marginTop: '0.25rem' }}>
                      {monthlyScrapSavings.toLocaleString('tr-TR', { maximumFractionDigits: 0 })} TL
                    </div>
                  </div>
                  <div style={{ background: 'rgba(2, 132, 199, 0.15)', border: '1px solid rgba(2, 132, 199, 0.4)', padding: '0.75rem', borderRadius: '6px', textAlign: 'center' }}>
                    <div style={{ fontSize: '0.72rem', color: '#e0f2fe', fontWeight: 600 }}>TOPLAM AYLIK KATMA DEĞER</div>
                    <div style={{ fontSize: '1.25rem', fontWeight: 800, color: '#38bdf8', marginTop: '0.25rem' }}>
                      {totalMonthlyBenefit.toLocaleString('tr-TR', { maximumFractionDigits: 0 })} TL / Ay
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: 2-WEEK PILOT PROGRAM (Section 20) */}
          {activeTab === 'poc' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ background: 'rgba(16, 185, 129, 0.08)', border: '1px solid rgba(16, 185, 129, 0.25)', padding: '0.85rem', borderRadius: '8px' }}>
                <div style={{ fontWeight: 700, color: '#34d399', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <Award size={18} />
                  <span>2 Haftalık Risksiz Pilot (Proof-of-Concept) Yol Haritası</span>
                </div>
                <p style={{ fontSize: '0.75rem', color: '#cbd5e1', margin: '0.25rem 0 0 0' }}>
                  Fabrikanızda hiçbir operasyonel riske girmeden 14 günlük pilot başlatıyoruz. 8 somut kriterle başlangıç değerleri ölçülür ve 14 gün sonraki net başarı raporlanır.
                </p>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '0.75rem' }}>
                <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '0.75rem', borderRadius: '6px' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--primary)' }}>1. Gün: Bağlantı</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>Excel veya ERP View bağlantısı 15 dakikada yapılır.</div>
                </div>
                <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '0.75rem', borderRadius: '6px' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#38bdf8' }}>3. Gün: İlk Brifing</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>Yöneticilere sabah 07:00'de ilk otomatik PDF iletilir.</div>
                </div>
                <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '0.75rem', borderRadius: '6px' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#fbbf24' }}>7. Gün: Ara Değerlendirme</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>Kronik duruşlar ve fire sapmaları masaya yatırılır.</div>
                </div>
                <div style={{ background: '#0b1120', border: '1px solid var(--border)', padding: '0.75rem', borderRadius: '6px' }}>
                  <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#34d399' }}>14. Gün: ROI Raporu</div>
                  <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>Kazanılan saat ve azalan fire yönetime sunulur.</div>
                </div>
              </div>

              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '0.75rem' }}>
                <h4 style={{ fontSize: '0.85rem', fontWeight: 700, marginBottom: '0.5rem' }}>Ölçülen 8 Somut Pilot Kriteri (Section 20)</h4>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', fontSize: '0.75rem' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#cbd5e1' }}>
                    <CheckCircle2 size={14} color="#34d399" /> Rapor hazırlama süresinde %100 düşüş
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#cbd5e1' }}>
                    <CheckCircle2 size={14} color="#34d399" /> Raporun sabah 07:00'de hazır olması
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#cbd5e1' }}>
                    <CheckCircle2 size={14} color="#34d399" /> Kritik arızaların aynı sabah fark edilmesi
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', color: '#cbd5e1' }}>
                    <CheckCircle2 size={14} color="#34d399" /> Raporlama tutarsızlıklarının sıfırlanması
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: FAQ */}
          {activeTab === 'faq' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              <div style={{ background: '#0b1120', padding: '0.85rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 600, fontSize: '0.85rem', color: '#38bdf8' }}>Fabrikamızdaki ERP sistemini bozar veya yavaşlatır mı?</div>
                <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '0.35rem', lineHeight: 1.4 }}>
                  Hayır. Sistem yalnızca SELECT sorguları kullanır ve 15 saniyelik zaman aşımı koruması içerir. DML (INSERT, UPDATE, DELETE) komutları kaynak kod seviyesinde engellidir.
                </div>
              </div>
              <div style={{ background: '#0b1120', padding: '0.85rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 600, fontSize: '0.85rem', color: '#38bdf8' }}>İnternetimiz kesilirse sabah brifingi çalışır mı?</div>
                <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '0.35rem', lineHeight: 1.4 }}>
                  Evet. Sistem %100 yereldir. SQLite veritabanı, analitik KPI motoru ve PDF oluşturucu tamamen yerel bilgisayarınızda çalışır.
                </div>
              </div>
              <div style={{ background: '#0b1120', padding: '0.85rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 600, fontSize: '0.85rem', color: '#38bdf8' }}>Üretim verilerimiz buluta sızabilir mi?</div>
                <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '0.35rem', lineHeight: 1.4 }}>
                  Hayır. Sistem dış ağa herhangi bir üretim verisi aktarmaz. İsteğe bağlı yapay zekâ yorumu kapalı tutulduğunda sıfır internet paketi transfer edilir.
                </div>
              </div>
              <div style={{ background: '#0b1120', padding: '0.85rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div style={{ fontWeight: 600, fontSize: '0.85rem', color: '#38bdf8' }}>ERP'miz yok, sadece Excel kullanıyoruz; uygun mu?</div>
                <div style={{ fontSize: '0.78rem', color: '#94a3b8', marginTop: '0.35rem', lineHeight: 1.4 }}>
                  Evet. Akıllı sütun eşleme motorumuz Excel ve CSV dosyalarınızı sütun adlarındaki küçük yazım farklılıklarına rağmen otomatik olarak tanır.
                </div>
              </div>
            </div>
          )}

        </div>

      </div>
    </div>
  );
};
