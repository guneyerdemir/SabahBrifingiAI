import React, { useState } from 'react';
import { X, Upload, Check, AlertCircle, FileSpreadsheet } from 'lucide-react';
import { inspectFile, confirmImport } from '../services/api';
import type { FileInspectResponse } from '../types';

interface UploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

const STANDARD_FIELDS: { key: string; label: string }[] = [
  { key: 'record_date', label: 'Tarih' },
  { key: 'shift', label: 'Vardiya' },
  { key: 'work_center', label: 'Üretim Hattı / Bölüm' },
  { key: 'machine_code', label: 'Makine / Tezgâh Kodu' },
  { key: 'product_code', label: 'Ürün Kodu' },
  { key: 'product_name', label: 'Ürün Adı' },
  { key: 'planned_qty', label: 'Planlanan Üretim Adedi' },
  { key: 'actual_qty', label: 'Gerçekleşen Üretim Adedi' },
  { key: 'good_qty', label: 'Sağlam Ürün Adedi' },
  { key: 'scrap_qty', label: 'Fire / Iskarta Adedi' },
  { key: 'planned_runtime_min', label: 'Planlanan Çalışma Süresi (dk)' },
  { key: 'actual_runtime_min', label: 'Gerçek Çalışma Süresi (dk)' },
  // Duruş
  { key: 'category', label: 'Duruş Kategorisi (PLANNED/UNPLANNED)' },
  { key: 'reason', label: 'Duruş Nedeni' },
  { key: 'duration_min', label: 'Duruş Süresi (dk)' },
  // Sipariş
  { key: 'order_no', label: 'Sipariş Numarası' },
  { key: 'customer_name', label: 'Müşteri Adı' },
  { key: 'order_qty', label: 'Sipariş Miktarı' },
  { key: 'delivered_qty', label: 'Sevk Edilen Miktar' },
  { key: 'planned_delivery_date', label: 'Termin Tarihi' },
];

export const UploadModal: React.FC<UploadModalProps> = ({ isOpen, onClose, onSuccess }) => {
  const [file, setFile] = useState<File | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [inspectData, setInspectData] = useState<FileInspectResponse | null>(null);
  const [mappings, setMappings] = useState<Record<string, string>>({});
  const [datasetType, setDatasetType] = useState<string>('COMBINED');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [importResult, setImportResult] = useState<any | null>(null);

  if (!isOpen) return null;

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const selected = e.target.files[0];
      setFile(selected);
      setErrorMsg(null);
      setIsLoading(true);

      try {
        const inspected = await inspectFile(selected);
        setInspectData(inspected);
        setMappings(inspected.suggested_mappings || {});
        setDatasetType(inspected.detected_type || 'COMBINED');
      } catch (err: any) {
        setErrorMsg(err.message || 'Dosya okunamadı.');
      } finally {
        setIsLoading(false);
      }
    }
  };

  const handleMappingChange = (colName: string, stdField: string) => {
    const updated = { ...mappings };
    if (!stdField) {
      delete updated[colName];
    } else {
      updated[colName] = stdField;
    }
    setMappings(updated);
  };

  const handleConfirm = async () => {
    if (!inspectData) return;
    setIsLoading(true);
    setErrorMsg(null);

    try {
      const res = await confirmImport(inspectData.file_name, datasetType, mappings);
      setImportResult(res);
      setTimeout(() => {
        onSuccess();
        handleClose();
      }, 1500);
    } catch (err: any) {
      setErrorMsg(err.message || 'İçe aktarma hatası oluştu.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleClose = () => {
    setFile(null);
    setInspectData(null);
    setMappings({});
    setErrorMsg(null);
    setImportResult(null);
    onClose();
  };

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
      <div className="glass-card" style={{ width: '100%', maxWidth: '820px', maxHeight: '90vh', overflowY: 'auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem' }}>
          <h2 style={{ fontSize: '1.2rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <FileSpreadsheet size={20} color="var(--primary)" />
            <span>Excel / CSV Veri Yükleme Sihirbazı</span>
          </h2>
          <button onClick={handleClose} style={{ background: 'none', border: 'none', color: 'var(--text-muted)', cursor: 'pointer' }}>
            <X size={20} />
          </button>
        </div>

        {errorMsg && (
          <div style={{ padding: '0.75rem', borderRadius: '8px', background: 'var(--rose-bg)', border: '1px solid var(--rose-border)', color: '#fb7185', marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.85rem' }}>
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        {importResult && (
          <div style={{ padding: '1rem', borderRadius: '8px', background: 'var(--emerald-bg)', border: '1px solid var(--emerald-border)', color: '#34d399', marginBottom: '1rem', textAlign: 'center' }}>
            <Check size={24} style={{ margin: '0 auto 0.5rem' }} />
            <h4>{importResult.message}</h4>
          </div>
        )}

        {/* 1. Aşama: Dosya Seçimi */}
        {!inspectData && (
          <div style={{
            border: '2px dashed var(--border-light)',
            borderRadius: '12px',
            padding: '2.5rem 1.5rem',
            textAlign: 'center',
            cursor: 'pointer',
            background: 'var(--bg-subtle)'
          }}>
            <input
              type="file"
              accept=".xlsx,.xls,.csv"
              onChange={handleFileChange}
              id="file-upload"
              style={{ display: 'none' }}
              disabled={isLoading}
            />
            <label htmlFor="file-upload" style={{ cursor: 'pointer', display: 'block' }}>
              <Upload size={36} color="var(--primary)" style={{ margin: '0 auto 0.75rem' }} />
              <h4 style={{ fontSize: '1rem', fontWeight: 600, marginBottom: '0.35rem' }}>
                {isLoading ? 'Dosya İnceleniyor...' : 'Excel veya CSV Dosyası Seçin ya da Buraya Sürükleyin'}
              </h4>
              <p style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                Desteklenen formatlar: .xlsx, .xls, .csv (Maksimum 50MB)
              </p>
            </label>
          </div>
        )}

        {/* 2. Aşama: Sütun Eşleme ve Önizleme */}
        {inspectData && !importResult && (
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', padding: '0.75rem 1rem', background: 'var(--bg-subtle)', borderRadius: '8px', flexWrap: 'wrap', gap: '0.5rem' }}>
              <div>
                <strong style={{ fontSize: '0.9rem' }}>{file?.name}</strong>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', marginLeft: '0.75rem' }}>
                  ({inspectData.total_preview_rows} satır okundu)
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Veri Tipi:</span>
                <select
                  value={datasetType}
                  onChange={(e) => setDatasetType(e.target.value)}
                  className="input-field"
                  style={{ padding: '0.25rem 0.5rem', fontSize: '0.8rem' }}
                >
                  <option value="COMBINED">Tümleşik (Üretim + Duruş + Sipariş)</option>
                  <option value="PRODUCTION">Yalnızca Üretim Kayıtları</option>
                  <option value="DOWNTIME">Yalnızca Duruş Kayıtları</option>
                  <option value="ORDER">Yalnızca Sipariş Kayıtları</option>
                </select>
              </div>
            </div>

            <h4 style={{ fontSize: '0.9rem', fontWeight: 600, marginBottom: '0.5rem' }}>
              Sütun Eşleştirme (Otomatik Eşleşenleri Doğrulayın):
            </h4>

            <div style={{ maxHeight: '220px', overflowY: 'auto', border: '1px solid var(--border)', borderRadius: '8px', marginBottom: '1rem' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
                <thead style={{ background: 'var(--bg-subtle)', position: 'sticky', top: 0 }}>
                  <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--border)' }}>
                    <th style={{ padding: '0.5rem 0.75rem' }}>Kaynak Sütun Adı</th>
                    <th style={{ padding: '0.5rem 0.75rem' }}>Eşleşen Standart Alan</th>
                    <th style={{ padding: '0.5rem 0.75rem' }}>Durum</th>
                  </tr>
                </thead>
                <tbody>
                  {inspectData.columns_found.map((col, idx) => {
                    const currentMapping = mappings[col] || '';
                    return (
                      <tr key={idx} style={{ borderBottom: '1px solid var(--border)' }}>
                        <td style={{ padding: '0.5rem 0.75rem', fontWeight: 600 }}>{col}</td>
                        <td style={{ padding: '0.5rem 0.75rem' }}>
                          <select
                            value={currentMapping}
                            onChange={(e) => handleMappingChange(col, e.target.value)}
                            className="input-field"
                            style={{ width: '100%', padding: '0.3rem 0.5rem', fontSize: '0.8rem' }}
                          >
                            <option value="">-- İçe Aktarma (Gözardı Et) --</option>
                            {STANDARD_FIELDS.map((sf) => (
                              <option key={sf.key} value={sf.key}>
                                {sf.label} ({sf.key})
                              </option>
                            ))}
                          </select>
                        </td>
                        <td style={{ padding: '0.5rem 0.75rem' }}>
                          {currentMapping ? (
                            <span className="badge badge-success">Eşleşti</span>
                          ) : (
                            <span className="badge badge-info">Atlandı</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Önizleme Satırları */}
            <h4 style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-muted)', marginBottom: '0.4rem' }}>
              İlk Satırların Önizlemesi:
            </h4>
            <div style={{ maxHeight: '140px', overflowX: 'auto', overflowY: 'auto', border: '1px solid var(--border)', borderRadius: '8px', marginBottom: '1.25rem' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                <thead style={{ background: 'var(--bg-subtle)' }}>
                  <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--border)' }}>
                    {inspectData.columns_found.map((col, i) => (
                      <th key={i} style={{ padding: '0.4rem 0.6rem', whiteSpace: 'nowrap' }}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {inspectData.preview_data.slice(0, 3).map((row, rIdx) => (
                    <tr key={rIdx} style={{ borderBottom: '1px solid var(--border)' }}>
                      {inspectData.columns_found.map((col, cIdx) => (
                        <td key={cIdx} style={{ padding: '0.4rem 0.6rem', whiteSpace: 'nowrap', color: 'var(--text-muted)' }}>
                          {row[col] !== undefined && row[col] !== null ? String(row[col]) : '—'}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem' }}>
              <button className="btn btn-secondary" onClick={handleClose} disabled={isLoading}>
                İptal
              </button>
              <button className="btn btn-primary" onClick={handleConfirm} disabled={isLoading}>
                {isLoading ? 'İçe Aktarılıyor...' : 'İçe Aktarmayı Onayla'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
