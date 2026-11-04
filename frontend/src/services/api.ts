import type { DailyBriefingReport, ReportSummary, FileInspectResponse, ThresholdSettings } from '../types';

const API_BASE = window.location.port === '5173' ? 'http://localhost:8000/api' : '/api';

export async function fetchLatestDate(): Promise<string> {
  const res = await fetch(`${API_BASE}/reports/latest-date`);
  if (!res.ok) throw new Error('Son tarih alınamadı.');
  const data = await res.json();
  return data.latest_date;
}

export async function fetchDailyReport(targetDate?: string, useAi: boolean = false): Promise<DailyBriefingReport> {
  const url = targetDate 
    ? `${API_BASE}/reports/generate?target_date=${targetDate}&use_ai=${useAi}`
    : `${API_BASE}/reports/generate?use_ai=${useAi}`;
  const res = await fetch(url, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Rapor üretilemedi.' }));
    throw new Error(err.detail || 'Rapor üretilemedi.');
  }
  return res.json();
}

export async function fetchReportHistory(): Promise<ReportSummary[]> {
  const res = await fetch(`${API_BASE}/reports/history`);
  if (!res.ok) throw new Error('Geçmiş raporlar alınamadı.');
  return res.json();
}

export function getReportPdfUrl(reportId: string): string {
  return `${API_BASE}/reports/${reportId}/pdf`;
}

export async function inspectFile(file: File): Promise<FileInspectResponse> {
  const formData = new FormData();
  formData.append('file', file);
  const res = await fetch(`${API_BASE}/upload/inspect`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Dosya incelenemedi.' }));
    throw new Error(err.detail || 'Dosya incelenemedi.');
  }
  return res.json();
}

export async function confirmImport(
  tempFileName: string,
  datasetType: string,
  mappings: Record<string, string>
): Promise<any> {
  const formData = new FormData();
  formData.append('temp_file_name', tempFileName);
  formData.append('dataset_type', datasetType);
  formData.append('mappings_json', JSON.stringify(mappings));

  const res = await fetch(`${API_BASE}/upload/confirm`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'İçe aktarma başarısız.' }));
    throw new Error(err.detail || 'İçe aktarma başarısız.');
  }
  return res.json();
}

export async function fetchSettings(): Promise<ThresholdSettings> {
  const res = await fetch(`${API_BASE}/settings/thresholds`);
  if (!res.ok) throw new Error('Ayarlar alınamadı.');
  return res.json();
}

export async function saveSettings(settings: ThresholdSettings): Promise<ThresholdSettings> {
  const res = await fetch(`${API_BASE}/settings/thresholds`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(settings),
  });
  if (!res.ok) throw new Error('Ayarlar kaydedilemedi.');
  return res.json();
}

// --- Aşama 2: ERP API Uç Noktaları ---
export async function testErpConnection(payload: any): Promise<any> {
  const res = await fetch(`${API_BASE}/erp/test-connection`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json();
}

export async function inspectErpViews(payload: any): Promise<any> {
  const res = await fetch(`${API_BASE}/erp/inspect`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json();
}

export async function syncErpData(targetDate: string, erpType: string, connectionString?: string): Promise<any> {
  const res = await fetch(`${API_BASE}/erp/sync`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target_date: targetDate, erp_type: erpType, connection_string: connectionString }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'ERP senkronizasyonu başarısız.' }));
    throw new Error(err.detail || 'ERP senkronizasyonu başarısız.');
  }
  return res.json();
}

// --- Aşama 2: SMTP API Uç Noktaları ---
export async function fetchSmtpConfig(): Promise<any> {
  const res = await fetch(`${API_BASE}/smtp/config`);
  if (!res.ok) throw new Error('SMTP ayarları alınamadı.');
  return res.json();
}

export async function saveSmtpConfig(config: any): Promise<any> {
  const res = await fetch(`${API_BASE}/smtp/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!res.ok) throw new Error('SMTP ayarları kaydedilemedi.');
  return res.json();
}

export async function testSmtpConnection(config: any): Promise<any> {
  const res = await fetch(`${API_BASE}/smtp/test-connection`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  return res.json();
}

export async function sendTestEmail(toEmail: string, config?: any): Promise<any> {
  const res = await fetch(`${API_BASE}/smtp/send-test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ to_email: toEmail, config }),
  });
  return res.json();
}

// --- Aşama 2: Otomasyon ve Zamanlayıcı API Uç Noktaları ---
export async function fetchAutomationStatus(): Promise<any> {
  const res = await fetch(`${API_BASE}/automation/status`);
  if (!res.ok) throw new Error('Otomasyon durumu alınamadı.');
  return res.json();
}

export async function saveAutomationConfig(config: any): Promise<any> {
  const res = await fetch(`${API_BASE}/automation/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!res.ok) throw new Error('Otomasyon yapılandırması kaydedilemedi.');
  return res.json();
}

export async function triggerAutomationNow(targetDate?: string, force: boolean = true): Promise<any> {
  const res = await fetch(`${API_BASE}/automation/trigger-now`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target_date: targetDate, force }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Otomasyon tetiklenemedi.' }));
    throw new Error(err.detail || 'Otomasyon tetiklenemedi.');
  }
  return res.json();
}

// --- Aşama 2: Çalışma Takvimi API Uç Noktaları ---
export async function fetchCalendarConfig(): Promise<any> {
  const res = await fetch(`${API_BASE}/calendar/config`);
  if (!res.ok) throw new Error('Takvim ayarları alınamadı.');
  return res.json();
}

export async function saveCalendarConfig(config: any): Promise<any> {
  const res = await fetch(`${API_BASE}/calendar/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  });
  if (!res.ok) throw new Error('Takvim ayarları kaydedilemedi.');
  return res.json();
}

// --- Retail Edition API Uç Noktaları ---
export async function fetchRetailBriefing(targetDate?: string): Promise<any> {
  const url = targetDate 
    ? `${API_BASE}/retail/briefing/latest?target_date=${targetDate}`
    : `${API_BASE}/retail/briefing/latest`;
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Perakende sabah brifingi alınamadı.' }));
    throw new Error(err.detail || 'Perakende sabah brifingi alınamadı.');
  }
  return res.json();
}

export function getRetailPdfUrl(targetDate?: string): string {
  return targetDate 
    ? `${API_BASE}/retail/briefing/pdf?target_date=${targetDate}`
    : `${API_BASE}/retail/briefing/pdf`;
}

export async function fetchRetailBranches(): Promise<any[]> {
  const res = await fetch(`${API_BASE}/retail/branches`);
  if (!res.ok) throw new Error('Şubeler alınamadı.');
  return res.json();
}

export async function postRetailManualSale(saleData: any): Promise<any> {
  const res = await fetch(`${API_BASE}/retail/manual-sales`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(saleData),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Manuel satış kaydedilemedi.' }));
    throw new Error(err.detail || 'Manuel satış kaydedilemedi.');
  }
  return res.json();
}

export async function postRetailSpoilage(spoilageData: any): Promise<any> {
  const res = await fetch(`${API_BASE}/retail/spoilage`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(spoilageData),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Fire kaydı oluşturulamadı.' }));
    throw new Error(err.detail || 'Fire kaydı oluşturulamadı.');
  }
  return res.json();
}

export async function postRetailCuttingPrep(prepData: any): Promise<any> {
  const res = await fetch(`${API_BASE}/retail/cutting-prep`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(prepData),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Kesim ve hazırlık kaydı oluşturulamadı.' }));
    throw new Error(err.detail || 'Kesim ve hazırlık kaydı oluşturulamadı.');
  }
  return res.json();
}
