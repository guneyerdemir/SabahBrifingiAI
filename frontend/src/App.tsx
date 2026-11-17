import { useEffect, useState } from 'react';
import { Header } from './components/Header';
import { KpiCardsGrid } from './components/KpiCardsGrid';
import { ExecutiveSummaryCard } from './components/ExecutiveSummaryCard';
import { AlertsSection } from './components/AlertsSection';
import { PrioritiesSection } from './components/PrioritiesSection';
import { MachinePerformanceTable } from './components/MachinePerformanceTable';
import { DowntimeParetoCard } from './components/DowntimeParetoCard';
import { OrderRiskTable } from './components/OrderRiskTable';
import { UploadModal } from './components/UploadModal';
import { HistoryModal } from './components/HistoryModal';
import { SettingsModal } from './components/SettingsModal';
import { ShowcaseModal } from './components/ShowcaseModal';
import { fetchLatestDate, fetchDailyReport, getReportPdfUrl } from './services/api';
import type { DailyBriefingReport } from './types';

export function App() {
  const [currentDate, setCurrentDate] = useState<string>('');
  const [report, setReport] = useState<DailyBriefingReport | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isPdfLoading, setIsPdfLoading] = useState<boolean>(false);
  const [isAiLoading, setIsAiLoading] = useState<boolean>(false);

  // Modallar
  const [isUploadOpen, setIsUploadOpen] = useState<boolean>(false);
  const [isHistoryOpen, setIsHistoryOpen] = useState<boolean>(false);
  const [isSettingsOpen, setIsSettingsOpen] = useState<boolean>(false);
  const [isShowcaseOpen, setIsShowcaseOpen] = useState<boolean>(false);

  // 1. İlk Açılış: Son Tarihi ve Brifingi Getir
  useEffect(() => {
    initDashboard();
  }, []);

  const initDashboard = async () => {
    setIsLoading(true);
    try {
      const date = await fetchLatestDate();
      setCurrentDate(date);
      await loadReport(date, false);
    } catch (e) {
      console.error('Başlangıç hatası:', e);
      // Fallback: bugünün tarihi
      const now = new Date();
      const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
      setCurrentDate(todayStr);
      await loadReport(todayStr, false);
    } finally {
      setIsLoading(false);
    }
  };

  const loadReport = async (date: string, useAi: boolean = false) => {
    try {
      const data = await fetchDailyReport(date, useAi);
      setReport(data);
    } catch (e) {
      console.error('Rapor yükleme hatası:', e);
    }
  };

  const handleDateChange = (newDate: string) => {
    setCurrentDate(newDate);
    setIsLoading(true);
    loadReport(newDate, false).finally(() => setIsLoading(false));
  };

  const handleDownloadPdf = () => {
    if (!report) return;
    setIsPdfLoading(true);
    const pdfUrl = getReportPdfUrl(report.id);
    const link = document.createElement('a');
    link.href = pdfUrl;
    link.download = `Sabah_Brifingi_${report.report_date}.pdf`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => setIsPdfLoading(false), 1000);
  };

  const handleGenerateAi = async () => {
    if (!report) return;
    setIsAiLoading(true);
    try {
      await loadReport(report.report_date, true);
    } finally {
      setIsAiLoading(false);
    }
  };

  const handleUploadSuccess = () => {
    initDashboard();
  };

  return (
    <div className="app-container">
      {/* 1. Üst Navigasyon ve Kontroller */}
      <Header
        currentDate={currentDate}
        onDateChange={handleDateChange}
        onOpenUpload={() => setIsUploadOpen(true)}
        onOpenHistory={() => setIsHistoryOpen(true)}
        onOpenSettings={() => setIsSettingsOpen(true)}
        onOpenShowcase={() => setIsShowcaseOpen(true)}
        onDownloadPdf={handleDownloadPdf}
        isPdfLoading={isPdfLoading}
      />

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: '4rem 1rem', color: 'var(--text-muted)' }}>
          <div style={{ width: '40px', height: '40px', border: '3px solid var(--border)', borderTopColor: 'var(--primary)', borderRadius: '50%', margin: '0 auto 1rem', animation: 'spin 1s linear infinite' }}></div>
          <h3>Sabah Brifingi Hazırlanıyor...</h3>
          <p style={{ fontSize: '0.85rem' }}>Operasyonel veriler okunuyor, KPI'lar ve sapmalar hesaplanıyor.</p>
          <style>{`@keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }`}</style>
        </div>
      ) : report ? (
        <>
          {/* 2. Dört Temel KPI Kartı */}
          <KpiCardsGrid
            attainmentPct={report.overall_attainment_pct}
            plannedQty={report.total_planned_qty}
            actualQty={report.total_actual_qty}
            scrapPct={report.overall_scrap_pct}
            scrapQty={report.total_scrap_qty}
            downtimeMin={report.total_downtime_min}
            unplannedDowntimeMin={report.overall_downtime_pct}
            otifPct={report.kpis.find(k => k.metric_key === 'otif_pct')?.metric_value ?? null}
          />

          {/* 3. Yönetici Sabah Brifingi Özeti */}
          <ExecutiveSummaryCard
            summaryText={report.executive_summary}
            aiNarrative={report.ai_narrative}
            dataQualityScore={report.data_quality_notes?.score_pct || 95}
            dataQualityNotes={report.data_quality_notes?.notes || []}
            onGenerateAi={handleGenerateAi}
            isAiLoading={isAiLoading}
          />

          {/* 4. Ana Panel Grid (Sol: Analitik Tablolar, Sağ: Uyarılar ve Aksiyonlar) */}
          <div className="grid-main">
            {/* Sol Kolon */}
            <div>
              <MachinePerformanceTable
                machines={report.machine_performances || []}
                shifts={report.shift_performances || []}
              />

              <DowntimeParetoCard
                causes={report.downtime_causes || []}
                totalDowntimeMin={report.total_downtime_min}
              />

              <OrderRiskTable
                orders={report.order_risks || []}
              />
            </div>

            {/* Sağ Kolon */}
            <div>
              <PrioritiesSection
                priorities={report.priorities || []}
              />

              <AlertsSection
                alerts={report.alerts || []}
              />
            </div>
          </div>
        </>
      ) : (
        <div className="glass-card" style={{ textAlign: 'center', padding: '3rem 1rem' }}>
          <h3>Veri Bulunamadı</h3>
          <p style={{ color: 'var(--text-muted)', margin: '0.75rem 0 1.5rem' }}>
            Seçili tarih için herhangi bir üretim kaydı bulunmamaktadır.
          </p>
          <button className="btn btn-primary" onClick={() => setIsUploadOpen(true)}>
            Örnek Veri Yükle
          </button>
        </div>
      )}

      {/* Modallar */}
      <UploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onSuccess={handleUploadSuccess}
      />

      <HistoryModal
        isOpen={isHistoryOpen}
        onClose={() => setIsHistoryOpen(false)}
        onSelectDate={handleDateChange}
      />

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
        currentDate={currentDate}
        onRefreshReport={() => loadReport(currentDate, false)}
      />

      <ShowcaseModal
        isOpen={isShowcaseOpen}
        onClose={() => setIsShowcaseOpen(false)}
        onOpenUpload={() => setIsUploadOpen(true)}
      />
    </div>
  );
}

export default App;
