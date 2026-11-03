import React, { useEffect, useState } from 'react';
import { 
  X, Settings, Save, Database, Clock, Mail, Calendar, 
  Play, RefreshCw, AlertCircle, CheckCircle2, ShieldAlert, Sparkles
} from 'lucide-react';
import { 
  fetchSettings, saveSettings,
  testErpConnection, inspectErpViews, syncErpData,
  fetchSmtpConfig, saveSmtpConfig, testSmtpConnection, sendTestEmail,
  fetchAutomationStatus, saveAutomationConfig, triggerAutomationNow,
  fetchCalendarConfig, saveCalendarConfig
} from '../services/api';
import type { ThresholdSettings } from '../types';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentDate?: string;
  onRefreshReport?: () => void;
}

type TabType = 'kpi' | 'erp' | 'automation' | 'smtp' | 'calendar';

export const SettingsModal: React.FC<SettingsModalProps> = ({ 
  isOpen, 
  onClose, 
  currentDate = '2026-10-02',
  onRefreshReport 
}) => {
  const [activeTab, setActiveTab] = useState<TabType>('kpi');
  const [isLoading, setIsLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  // 1. KPI Form State
  const [kpiForm, setKpiForm] = useState<ThresholdSettings>({
    min_attainment_pct: 85,
    warning_attainment_pct: 92,
    max_scrap_pct: 3.5,
    warning_scrap_pct: 2.5,
    max_unplanned_downtime_min: 60,
    chronic_downtime_count: 3,
    ai_enabled: true,
    ai_provider: 'INTERNAL',
    openai_model: 'gpt-4o-mini',
    openai_api_key: '',
    local_llm_url: 'http://localhost:11434/v1',
  });

  // 2. ERP Form State
  const [erpForm, setErpForm] = useState({
    erp_type: 'DEMO_SIMULATOR',
    connection_string: '',
    production_view: 'vw_SabahBrifingi_Uretim',
    downtime_view: 'vw_SabahBrifingi_Duruslar',
    orders_view: 'vw_SabahBrifingi_Siparisler',
  });
  const [erpInspectResult, setErpInspectResult] = useState<any>(null);

  // 3. Automation Form State
  const [autoForm, setAutoForm] = useState({
    enabled: true,
    run_time: '07:00',
    auto_erp_sync: true,
    erp_type: 'DEMO_SIMULATOR',
    erp_connection_string: '',
    auto_email: false,
  });
  const [autoStatus, setAutoStatus] = useState<any>(null);

  // 4. SMTP Form State
  const [smtpForm, setSmtpForm] = useState({
    enabled: false,
    smtp_server: 'smtp.gmail.com',
    smtp_port: 587,
    use_tls: true,
    use_ssl: false,
    username: '',
    password: '',
    sender_email: 'sabah.brifingi@firma.com',
    sender_name: 'Sabah Brifingi AI',
    recipients: ['fabrika_yonetim@firma.com'],
  });
  const [testEmailRecipient, setTestEmailRecipient] = useState('');

  // 5. Calendar Form State
  const [calForm, setCalForm] = useState({
    work_saturday: true,
    work_sunday: false,
    shifts: [
      { id: 1, name: '1. Vardiya (Gündüz)', start_time: '08:00', end_time: '16:00', is_night_shift: false },
      { id: 2, name: '2. Vardiya (Akşam)', start_time: '16:00', end_time: '00:00', is_night_shift: false },
      { id: 3, name: '3. Vardiya (Gece)', start_time: '00:00', end_time: '08:00', is_night_shift: true },
    ],
    fixed_holidays: ['01-01', '04-23', '05-01', '05-19', '07-15', '08-30', '10-29'],
    custom_holidays: [] as string[],
  });

  useEffect(() => {
    if (isOpen) {
      loadAllSettings();
    }
  }, [isOpen]);

  const loadAllSettings = async () => {
    try {
      const [kpis, auto, smtp, cal] = await Promise.all([
        fetchSettings().catch(() => null),
        fetchAutomationStatus().catch(() => null),
        fetchSmtpConfig().catch(() => null),
        fetchCalendarConfig().catch(() => null),
      ]);

      if (kpis) setKpiForm(kpis);
      if (auto) {
        setAutoStatus(auto);
        setAutoForm({
          enabled: auto.job_enabled,
          run_time: auto.run_time,
          auto_erp_sync: auto.auto_erp_sync,
          erp_type: auto.erp_type,
          erp_connection_string: '',
          auto_email: auto.auto_email,
        });
      }
      if (smtp) setSmtpForm(smtp);
      if (cal) setCalForm(cal);
    } catch (e) {
      console.error('Ayarlar yüklenirken hata:', e);
    }
  };

  const showFeedback = (text: string, type: 'success' | 'error' = 'success') => {
    setStatusMessage({ text, type });
    setTimeout(() => setStatusMessage(null), 4000);
  };

  // --- Handlers ---
  const handleSaveKpi = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const updated = await saveSettings(kpiForm);
      setKpiForm(updated);
      showFeedback('Tolerans ayarları başarıyla kaydedildi!');
    } catch (err: any) {
      showFeedback(err.message || 'Kayıt başarısız', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleTestErp = async () => {
    setIsLoading(true);
    try {
      const res = await testErpConnection(erpForm);
      if (res.success) {
        showFeedback('ERP bağlantısı ve salt okunur erişim başarılı!');
      } else {
        showFeedback(res.message, 'error');
      }
    } catch (err: any) {
      showFeedback(err.message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleInspectErp = async () => {
    setIsLoading(true);
    try {
      const res = await inspectErpViews(erpForm);
      setErpInspectResult(res);
    } catch (err: any) {
      setErpInspectResult({ all_views_ready: false, error: err.message });
    } finally {
      setIsLoading(false);
    }
  };

  const handleSyncErp = async () => {
    setIsLoading(true);
    try {
      const res = await syncErpData(currentDate, erpForm.erp_type, erpForm.connection_string);
      showFeedback(res.message || 'ERP verileri başarıyla aktarıldı!');
      if (onRefreshReport) onRefreshReport();
    } catch (err: any) {
      showFeedback(err.message || 'Senkronizasyon hatası', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSaveAutomation = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const res = await saveAutomationConfig(autoForm);
      setAutoStatus(res);
      showFeedback('Otomasyon ve zamanlayıcı yapılandırması güncellendi!');
    } catch (err: any) {
      showFeedback(err.message || 'Kaydedilemedi', 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleTriggerNow = async () => {
    setIsLoading(true);
    try {
      const res = await triggerAutomationNow(currentDate, true);
      if (res.success) {
        showFeedback(`Sabah Brifingi döngüsü tamamlandı! (ID: ${res.report_id})`);
        const status = await fetchAutomationStatus();
        setAutoStatus(status);
        if (onRefreshReport) onRefreshReport();
      } else {
        showFeedback(res.message || 'Çalıştırma başarısız', 'error');
      }
    } catch (err: any) {
      showFeedback(err.message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSaveSmtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const updated = await saveSmtpConfig(smtpForm);
      setSmtpForm(updated);
      showFeedback('SMTP e-posta dağıtım ayarları kaydedildi!');
    } catch (err: any) {
      showFeedback(err.message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleTestSmtp = async () => {
    setIsLoading(true);
    try {
      const res = await testSmtpConnection(smtpForm);
      if (res.success) {
        showFeedback(res.message);
      } else {
        showFeedback(res.message, 'error');
      }
    } catch (err: any) {
      showFeedback(err.message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSendTestEmail = async () => {
    if (!testEmailRecipient) {
      showFeedback('Lütfen alıcı e-posta adresi girin.', 'error');
      return;
    }
    setIsLoading(true);
    try {
      const res = await sendTestEmail(testEmailRecipient, smtpForm);
      if (res.success) {
        showFeedback(res.message);
      } else {
        showFeedback(res.message, 'error');
      }
    } catch (err: any) {
      showFeedback(err.message, 'error');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSaveCalendar = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    try {
      const updated = await saveCalendarConfig(calForm);
      setCalForm(updated);
      showFeedback('Çalışma takvimi ve vardiya ayarları kaydedildi!');
    } catch (err: any) {
      showFeedback(err.message, 'error');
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
      background: 'rgba(0, 0, 0, 0.8)',
      backdropFilter: 'blur(6px)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      zIndex: 1000,
      padding: '1.5rem'
    }}>
      <div className="glass-card" style={{ width: '100%', maxWidth: '780px', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}>
        
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', paddingBottom: '1rem', borderBottom: '1px solid var(--border)' }}>
          <h2 style={{ fontSize: '1.25rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <Settings size={22} color="var(--primary)" />
            <span>Sistem, Otomasyon & ERP Yapılandırması</span>
          </h2>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <X size={20} />
          </button>
        </div>

        {/* Status Notification */}
        {statusMessage && (
          <div style={{
            padding: '0.65rem 1rem',
            margin: '0.75rem 0 0 0',
            borderRadius: '6px',
            fontSize: '0.85rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            background: statusMessage.type === 'success' ? 'var(--emerald-bg)' : 'rgba(239, 68, 68, 0.15)',
            color: statusMessage.type === 'success' ? '#34d399' : '#f87171',
            border: `1px solid ${statusMessage.type === 'success' ? 'rgba(52, 211, 153, 0.3)' : 'rgba(239, 68, 68, 0.3)'}`
          }}>
            {statusMessage.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{statusMessage.text}</span>
          </div>
        )}

        {/* Tab Navigation */}
        <div style={{ display: 'flex', gap: '0.5rem', margin: '1rem 0', borderBottom: '1px solid var(--border)', overflowX: 'auto', paddingBottom: '0.5rem' }}>
          <button 
            type="button"
            className={`btn ${activeTab === 'kpi' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            onClick={() => setActiveTab('kpi')}
          >
            <Settings size={14} /> Toleranslar & AI
          </button>

          <button 
            type="button"
            className={`btn ${activeTab === 'erp' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            onClick={() => setActiveTab('erp')}
          >
            <Database size={14} /> ERP Entegrasyonu
          </button>

          <button 
            type="button"
            className={`btn ${activeTab === 'automation' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            onClick={() => setActiveTab('automation')}
          >
            <Clock size={14} /> Otomasyon & Zamanlayıcı
          </button>

          <button 
            type="button"
            className={`btn ${activeTab === 'smtp' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            onClick={() => setActiveTab('smtp')}
          >
            <Mail size={14} /> E-Posta Dağıtımı
          </button>

          <button 
            type="button"
            className={`btn ${activeTab === 'calendar' ? 'btn-primary' : 'btn-secondary'}`}
            style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            onClick={() => setActiveTab('calendar')}
          >
            <Calendar size={14} /> Takvim & Vardiya
          </button>
        </div>

        {/* Tab Contents */}
        <div style={{ flex: 1, overflowY: 'auto', paddingRight: '0.5rem' }}>

          {/* TAB 1: KPI & AI */}
          {activeTab === 'kpi' && (
            <form onSubmit={handleSaveKpi} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                  Kritik Üretim Gerçekleşme Eşiği (%)
                </label>
                <input
                  type="number"
                  step="0.5"
                  className="input-field"
                  style={{ width: '100%' }}
                  value={kpiForm.min_attainment_pct}
                  onChange={(e) => setKpiForm({ ...kpiForm, min_attainment_pct: parseFloat(e.target.value) })}
                />
                <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>Bu oranın altı kırmızı kritik üretim açığı alarmı üretir.</span>
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                  Kritik Fire / Iskarta Eşiği (%)
                </label>
                <input
                  type="number"
                  step="0.1"
                  className="input-field"
                  style={{ width: '100%' }}
                  value={kpiForm.max_scrap_pct}
                  onChange={(e) => setKpiForm({ ...kpiForm, max_scrap_pct: parseFloat(e.target.value) })}
                />
                <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>Bu oranın üzeri kırmızı fire alarmı üretir.</span>
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                  Maksimum Plansız Duruş Toleransı (Dakika)
                </label>
                <input
                  type="number"
                  className="input-field"
                  style={{ width: '100%' }}
                  value={kpiForm.max_unplanned_downtime_min}
                  onChange={(e) => setKpiForm({ ...kpiForm, max_unplanned_downtime_min: parseFloat(e.target.value) })}
                />
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                  Kronik Mikro Duruş Sayısı Eşiği (Günlük Tekrar)
                </label>
                <input
                  type="number"
                  className="input-field"
                  style={{ width: '100%' }}
                  value={kpiForm.chronic_downtime_count}
                  onChange={(e) => setKpiForm({ ...kpiForm, chronic_downtime_count: parseInt(e.target.value) })}
                />
              </div>

              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '1rem', marginTop: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
                  <h4 style={{ fontSize: '0.95rem', fontWeight: 700, color: 'var(--text-main)', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <Sparkles size={16} color="#818cf8" />
                    <span>Yapay Zekâ (AI & NLG) Ayarları</span>
                  </h4>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <input
                      type="checkbox"
                      id="ai-toggle"
                      checked={kpiForm.ai_enabled}
                      onChange={(e) => setKpiForm({ ...kpiForm, ai_enabled: e.target.checked })}
                      style={{ width: '16px', height: '16px', cursor: 'pointer' }}
                    />
                    <label htmlFor="ai-toggle" style={{ fontSize: '0.85rem', cursor: 'pointer', fontWeight: 600 }}>
                      AI Motorunu Etkinleştir
                    </label>
                  </div>
                </div>

                {kpiForm.ai_enabled && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem', padding: '0.85rem', background: 'var(--bg-subtle)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                    <div>
                      <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                        Yapay Zekâ Sağlayıcısı (AI Provider)
                      </label>
                      <select
                        className="input-field"
                        style={{ width: '100%' }}
                        value={kpiForm.ai_provider || 'INTERNAL'}
                        onChange={(e) => setKpiForm({ ...kpiForm, ai_provider: e.target.value as any })}
                      >
                        <option value="INTERNAL">Dahili Zekâ Motoru (NLG — %100 Çevrimdışı, Sıfır Kurulum / Önerilen)</option>
                        <option value="OPENAI">OpenAI Bulut Servisi (GPT-4o-mini / GPT-4o — API Anahtarı Gerekir)</option>
                        <option value="OLLAMA">Ollama Yerel LLM (Llama 3 / Mistral — Fabrika İçi Sunucu)</option>
                      </select>
                    </div>

                    {kpiForm.ai_provider === 'OPENAI' && (
                      <>
                        <div>
                          <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                            OpenAI API Anahtarı
                          </label>
                          <input
                            type="password"
                            placeholder="sk-proj-..."
                            className="input-field"
                            style={{ width: '100%' }}
                            value={kpiForm.openai_api_key || ''}
                            onChange={(e) => setKpiForm({ ...kpiForm, openai_api_key: e.target.value })}
                          />
                          <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>API anahtarınız yerel SQLite veritabanında güvenle saklanır.</span>
                        </div>
                        <div>
                          <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                            Model Adı
                          </label>
                          <input
                            type="text"
                            placeholder="gpt-4o-mini"
                            className="input-field"
                            style={{ width: '100%' }}
                            value={kpiForm.openai_model || 'gpt-4o-mini'}
                            onChange={(e) => setKpiForm({ ...kpiForm, openai_model: e.target.value })}
                          />
                        </div>
                      </>
                    )}

                    {kpiForm.ai_provider === 'OLLAMA' && (
                      <>
                        <div>
                          <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                            Yerel Ollama URL Adresi
                          </label>
                          <input
                            type="text"
                            placeholder="http://localhost:11434/v1"
                            className="input-field"
                            style={{ width: '100%' }}
                            value={kpiForm.local_llm_url || 'http://localhost:11434/v1'}
                            onChange={(e) => setKpiForm({ ...kpiForm, local_llm_url: e.target.value })}
                          />
                          <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>Fabrika iç ağındaki Ollama OpenAI-uyumlu uç noktası.</span>
                        </div>
                        <div>
                          <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                            Yerel Model Adı
                          </label>
                          <input
                            type="text"
                            placeholder="llama3"
                            className="input-field"
                            style={{ width: '100%' }}
                            value={kpiForm.openai_model || 'llama3'}
                            onChange={(e) => setKpiForm({ ...kpiForm, openai_model: e.target.value })}
                          />
                        </div>
                      </>
                    )}

                    <div style={{ padding: '0.5rem 0.75rem', borderRadius: '6px', background: 'rgba(99, 102, 241, 0.08)', border: '1px solid rgba(99, 102, 241, 0.2)', fontSize: '0.75rem', color: '#a5b4fc', lineHeight: 1.4 }}>
                      💡 <strong>Güvenlik & Determinizm Garantisi:</strong> Harici servis kapalı veya ulaşılamaz olduğunda, sistem otomatik olarak dahili kural motoruna yumuşak geçiş (fallback) yapar. Asla halüsinasyon veya sahte KPI üretilmez.
                    </div>
                  </div>
                )}
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '1rem' }}>
                <button type="submit" className="btn btn-primary" disabled={isLoading}>
                  <Save size={16} /> <span>Toleransları Kaydet</span>
                </button>
              </div>
            </form>
          )}

          {/* TAB 2: ERP INTEGRATION */}
          {activeTab === 'erp' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', borderRadius: '6px', padding: '0.75rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: '#38bdf8', fontWeight: 600, fontSize: '0.85rem' }}>
                  <ShieldAlert size={16} />
                  <span>%100 Salt Okunur (Read-Only) Güvenlik Garantisi</span>
                </div>
                <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', margin: '0.35rem 0 0 0', lineHeight: 1.4 }}>
                  Sabah Brifingi ERP motoru veritabanınızda yalnızca özel SQL Görünümlerini (Views) sorgular. INSERT, UPDATE veya DELETE komutları güvenlik filtresi tarafından kesinlikle engellenir.
                </p>
              </div>

              <div>
                <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                  ERP Sistemi Türü
                </label>
                <select
                  className="input-field"
                  style={{ width: '100%' }}
                  value={erpForm.erp_type}
                  onChange={(e) => setErpForm({ ...erpForm, erp_type: e.target.value })}
                >
                  <option value="DEMO_SIMULATOR">Demo / Test ERP Simülatörü (Kurulum Gerektirmez)</option>
                  <option value="LOGO">Logo Tiger / Logo GO (MS SQL View)</option>
                  <option value="MIKRO">Mikro Yazılım v15 / v16 / v17 (MS SQL View)</option>
                  <option value="NETSIS">Netsis Standard / Enterprise (SQL View)</option>
                  <option value="GENERIC_SQL">Özel Veritabanı (Generic SQL View)</option>
                </select>
              </div>

              {erpForm.erp_type !== 'DEMO_SIMULATOR' && (
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                    SQL Bağlantı Dizesi (Connection String)
                  </label>
                  <input
                    type="password"
                    placeholder="mssql+pyodbc://readonly_user:password@192.168.1.100/DB_NAME?driver=ODBC+Driver+17+for+SQL+Server"
                    className="input-field"
                    style={{ width: '100%', fontFamily: 'monospace' }}
                    value={erpForm.connection_string}
                    onChange={(e) => setErpForm({ ...erpForm, connection_string: e.target.value })}
                  />
                  <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>
                    Kimlik bilgileri yerel veritabanında saklanır; dış ağa aktarılmaz.
                  </span>
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '0.75rem' }}>
                <div>
                  <label style={{ fontSize: '0.78rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Üretim Görünümü</label>
                  <input
                    type="text"
                    className="input-field"
                    style={{ width: '100%', fontSize: '0.8rem' }}
                    value={erpForm.production_view}
                    onChange={(e) => setErpForm({ ...erpForm, production_view: e.target.value })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.78rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Duruş Görünümü</label>
                  <input
                    type="text"
                    className="input-field"
                    style={{ width: '100%', fontSize: '0.8rem' }}
                    value={erpForm.downtime_view}
                    onChange={(e) => setErpForm({ ...erpForm, downtime_view: e.target.value })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.78rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Sipariş Görünümü</label>
                  <input
                    type="text"
                    className="input-field"
                    style={{ width: '100%', fontSize: '0.8rem' }}
                    value={erpForm.orders_view}
                    onChange={(e) => setErpForm({ ...erpForm, orders_view: e.target.value })}
                  />
                </div>
              </div>

              {/* Action Buttons */}
              <div style={{ display: 'flex', gap: '0.75rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
                <button type="button" className="btn btn-secondary" onClick={handleTestErp} disabled={isLoading}>
                  <RefreshCw size={14} /> <span>Bağlantıyı Test Et</span>
                </button>
                <button type="button" className="btn btn-secondary" onClick={handleInspectErp} disabled={isLoading}>
                  <Database size={14} /> <span>Görünümleri İncele</span>
                </button>
                <button type="button" className="btn btn-primary" onClick={handleSyncErp} disabled={isLoading}>
                  <Play size={14} /> <span>{currentDate} Verilerini ERP'den Çek</span>
                </button>
              </div>

              {/* Inspection Preview */}
              {erpInspectResult && (
                <div style={{ background: '#0b1120', padding: '0.75rem', borderRadius: '6px', fontSize: '0.75rem', border: '1px solid var(--border)' }}>
                  <div style={{ fontWeight: 600, color: erpInspectResult.all_views_ready ? '#34d399' : '#f87171', marginBottom: '0.4rem' }}>
                    {erpInspectResult.all_views_ready ? '✓ Tüm SQL Görünümleri Hazır' : '⚠ Eksik Görünüm veya Bağlantı Hatası'}
                  </div>
                  <pre style={{ margin: 0, overflowX: 'auto', color: '#94a3b8' }}>
                    {JSON.stringify(erpInspectResult.views, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}

          {/* TAB 3: AUTOMATION & SCHEDULER */}
          {activeTab === 'automation' && (
            <form onSubmit={handleSaveAutomation} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', background: 'rgba(255,255,255,0.03)', padding: '0.85rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '0.9rem' }}>Otomatik Sabah Brifingi Zamanlayıcısı</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Her iş günü sabah belirlenen saatte dünün raporunu otomatik üretir.</div>
                </div>
                <input
                  type="checkbox"
                  checked={autoForm.enabled}
                  onChange={(e) => setAutoForm({ ...autoForm, enabled: e.target.checked })}
                  style={{ width: '20px', height: '20px', cursor: 'pointer' }}
                />
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem' }}>
                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                    Sabah Çalışma Saati (HH:MM)
                  </label>
                  <input
                    type="time"
                    className="input-field"
                    style={{ width: '100%' }}
                    value={autoForm.run_time}
                    onChange={(e) => setAutoForm({ ...autoForm, run_time: e.target.value })}
                  />
                  <span style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>Önerilen: 07:00 (Yönetici gelmeden önce)</span>
                </div>

                <div>
                  <label style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--text-muted)', display: 'block', marginBottom: '0.35rem' }}>
                    ERP Senkronizasyon Modu
                  </label>
                  <select
                    className="input-field"
                    style={{ width: '100%' }}
                    value={autoForm.erp_type}
                    onChange={(e) => setAutoForm({ ...autoForm, erp_type: e.target.value })}
                  >
                    <option value="DEMO_SIMULATOR">Demo ERP Simülatörü</option>
                    <option value="LOGO">Logo Tiger / GO</option>
                    <option value="MIKRO">Mikro v15 / v16 / v17</option>
                    <option value="NETSIS">Netsis</option>
                    <option value="GENERIC_SQL">Özel SQL View</option>
                  </select>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', background: 'rgba(255,255,255,0.02)', padding: '0.75rem', borderRadius: '6px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <input
                    type="checkbox"
                    id="auto-erp-sync"
                    checked={autoForm.auto_erp_sync}
                    onChange={(e) => setAutoForm({ ...autoForm, auto_erp_sync: e.target.checked })}
                    style={{ width: '16px', height: '16px', cursor: 'pointer' }}
                  />
                  <label htmlFor="auto-erp-sync" style={{ fontSize: '0.85rem', cursor: 'pointer' }}>
                    Brifing öncesi canlı ERP verisini otomatik çek
                  </label>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <input
                    type="checkbox"
                    id="auto-email-dispatch"
                    checked={autoForm.auto_email}
                    onChange={(e) => setAutoForm({ ...autoForm, auto_email: e.target.checked })}
                    style={{ width: '16px', height: '16px', cursor: 'pointer' }}
                  />
                  <label htmlFor="auto-email-dispatch" style={{ fontSize: '0.85rem', cursor: 'pointer' }}>
                    Rapor üretildiğinde yöneticilere A4 PDF olarak e-postala
                  </label>
                </div>
              </div>

              {/* Status and Last Run Log */}
              {autoStatus && (
                <div style={{ background: '#0b1120', padding: '0.75rem', borderRadius: '6px', fontSize: '0.78rem', border: '1px solid var(--border)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.4rem' }}>
                    <span>Zamanlayıcı Durumu: <strong>{autoStatus.is_running ? '🟢 Çalışıyor' : '🔴 Durduruldu'}</strong></span>
                    <span>Son Durum: <strong>{autoStatus.last_run_status || 'Beklemede'}</strong></span>
                  </div>
                  {autoStatus.last_run_at && (
                    <div style={{ color: 'var(--text-dim)', marginBottom: '0.4rem' }}>Son Çalışma: {autoStatus.last_run_at}</div>
                  )}
                  {autoStatus.last_run_log && (
                    <pre style={{ margin: 0, padding: '0.5rem', background: 'rgba(0,0,0,0.3)', borderRadius: '4px', fontSize: '0.7rem', color: '#94a3b8', maxHeight: '100px', overflowY: 'auto' }}>
                      {autoStatus.last_run_log}
                    </pre>
                  )}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.5rem' }}>
                <button type="button" className="btn btn-secondary" onClick={handleTriggerNow} disabled={isLoading} style={{ borderColor: 'var(--primary)' }}>
                  <Play size={14} color="var(--primary)" /> <span>Şimdi Çalıştır (Manuel Tetikle)</span>
                </button>
                <button type="submit" className="btn btn-primary" disabled={isLoading}>
                  <Save size={16} /> <span>Zamanlayıcıyı Kaydet</span>
                </button>
              </div>
            </form>
          )}

          {/* TAB 4: SMTP EMAIL */}
          {activeTab === 'smtp' && (
            <form onSubmit={handleSaveSmtp} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <input
                  type="checkbox"
                  id="smtp-enabled"
                  checked={smtpForm.enabled}
                  onChange={(e) => setSmtpForm({ ...smtpForm, enabled: e.target.checked })}
                  style={{ width: '18px', height: '18px', cursor: 'pointer' }}
                />
                <label htmlFor="smtp-enabled" style={{ fontSize: '0.9rem', fontWeight: 600, cursor: 'pointer' }}>
                  E-Posta (SMTP) Dağıtım Servisini Etkinleştir
                </label>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: '0.75rem' }}>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>SMTP Sunucu Adresi</label>
                  <input
                    type="text"
                    className="input-field"
                    style={{ width: '100%' }}
                    placeholder="smtp.gmail.com veya mail.firma.com"
                    value={smtpForm.smtp_server}
                    onChange={(e) => setSmtpForm({ ...smtpForm, smtp_server: e.target.value })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Port</label>
                  <input
                    type="number"
                    className="input-field"
                    style={{ width: '100%' }}
                    value={smtpForm.smtp_port}
                    onChange={(e) => setSmtpForm({ ...smtpForm, smtp_port: parseInt(e.target.value) })}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Kullanıcı Adı / E-Posta</label>
                  <input
                    type="text"
                    className="input-field"
                    style={{ width: '100%' }}
                    value={smtpForm.username}
                    onChange={(e) => setSmtpForm({ ...smtpForm, username: e.target.value })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Parola / Uygulama Şifresi</label>
                  <input
                    type="password"
                    className="input-field"
                    style={{ width: '100%' }}
                    value={smtpForm.password || ''}
                    onChange={(e) => setSmtpForm({ ...smtpForm, password: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.25rem' }}>Alıcı E-Posta Listesi (Virgülle ayırın)</label>
                <input
                  type="text"
                  className="input-field"
                  style={{ width: '100%' }}
                  placeholder="genel_mudur@firma.com, uretim@firma.com, kalite@firma.com"
                  value={Array.isArray(smtpForm.recipients) ? smtpForm.recipients.join(', ') : ''}
                  onChange={(e) => setSmtpForm({ 
                    ...smtpForm, 
                    recipients: e.target.value.split(',').map(s => s.trim()).filter(Boolean) 
                  })}
                />
              </div>

              {/* Test Email Row */}
              <div style={{ borderTop: '1px solid var(--border)', paddingTop: '0.75rem', display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                <input
                  type="email"
                  placeholder="test@firma.com"
                  className="input-field"
                  style={{ flex: 1, fontSize: '0.8rem' }}
                  value={testEmailRecipient}
                  onChange={(e) => setTestEmailRecipient(e.target.value)}
                />
                <button type="button" className="btn btn-secondary" onClick={handleSendTestEmail} disabled={isLoading} style={{ fontSize: '0.8rem' }}>
                  <Mail size={14} /> Test E-Postası Gönder
                </button>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '0.5rem' }}>
                <button type="button" className="btn btn-secondary" onClick={handleTestSmtp} disabled={isLoading}>
                  <RefreshCw size={14} /> Bağlantıyı Test Et
                </button>
                <button type="submit" className="btn btn-primary" disabled={isLoading}>
                  <Save size={16} /> SMTP Ayarlarını Kaydet
                </button>
              </div>
            </form>
          )}

          {/* TAB 5: CALENDAR & SHIFTS */}
          {activeTab === 'calendar' && (
            <form onSubmit={handleSaveCalendar} style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ background: 'rgba(255,255,255,0.02)', padding: '0.75rem', borderRadius: '6px', border: '1px solid var(--border)' }}>
                <h4 style={{ fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.5rem' }}>Haftalık Çalışma Düzeni</h4>
                <div style={{ display: 'flex', gap: '1.5rem' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.85rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={calForm.work_saturday}
                      onChange={(e) => setCalForm({ ...calForm, work_saturday: e.target.checked })}
                      style={{ cursor: 'pointer' }}
                    />
                    Cumartesi Çalışma Var
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.85rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={calForm.work_sunday}
                      onChange={(e) => setCalForm({ ...calForm, work_sunday: e.target.checked })}
                      style={{ cursor: 'pointer' }}
                    />
                    Pazar Çalışma Var
                  </label>
                </div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)', marginTop: '0.35rem' }}>
                  Pazartesi sabahı brifinginde Cumartesi çalışılmıyorsa Cuma gününün performansı değerlendirilir.
                </div>
              </div>

              <div>
                <h4 style={{ fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.5rem' }}>Fabrika Vardiya Tanımları</h4>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                  {calForm.shifts.map((s, idx) => (
                    <div key={s.id} style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr', gap: '0.5rem', background: '#0b1120', padding: '0.5rem', borderRadius: '4px' }}>
                      <input
                        type="text"
                        className="input-field"
                        value={s.name}
                        onChange={(e) => {
                          const updated = [...calForm.shifts];
                          updated[idx].name = e.target.value;
                          setCalForm({ ...calForm, shifts: updated });
                        }}
                      />
                      <input
                        type="time"
                        className="input-field"
                        value={s.start_time}
                        onChange={(e) => {
                          const updated = [...calForm.shifts];
                          updated[idx].start_time = e.target.value;
                          setCalForm({ ...calForm, shifts: updated });
                        }}
                      />
                      <input
                        type="time"
                        className="input-field"
                        value={s.end_time}
                        onChange={(e) => {
                          const updated = [...calForm.shifts];
                          updated[idx].end_time = e.target.value;
                          setCalForm({ ...calForm, shifts: updated });
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 style={{ fontSize: '0.85rem', fontWeight: 600, marginBottom: '0.35rem' }}>Sabit Resmi Tatiller (Ay-Gün)</h4>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem' }}>
                  {calForm.fixed_holidays.map((h) => (
                    <span key={h} style={{ fontSize: '0.75rem', padding: '0.2rem 0.5rem', background: 'var(--border)', borderRadius: '4px', color: '#e2e8f0' }}>
                      {h}
                    </span>
                  ))}
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '0.5rem' }}>
                <button type="submit" className="btn btn-primary" disabled={isLoading}>
                  <Save size={16} /> Takvim Ayarlarını Kaydet
                </button>
              </div>
            </form>
          )}

        </div>

      </div>
    </div>
  );
};
