export interface KpiItem {
  metric_key: string;
  metric_name: string;
  category: string;
  metric_value: number | null;
  target_value?: number | null;
  deviation_value?: number | null;
  unit: string;
  formula_repr?: string | null;
  data_adequacy: string;
}

export interface MachinePerformance {
  machine_code: string;
  planned_qty: number | null;
  actual_qty: number | null;
  attainment_pct: number | null;
  scrap_qty: number | null;
  scrap_pct: number | null;
  downtime_min: number;
  status: 'NORMAL' | 'WARNING' | 'CRITICAL';
}

export interface ShiftPerformance {
  shift: string;
  planned_qty: number | null;
  actual_qty: number | null;
  attainment_pct: number | null;
  scrap_qty: number | null;
  scrap_pct: number | null;
}

export interface DowntimeCause {
  reason: string;
  category: string;
  total_duration_min: number;
  percentage_of_total: number;
  frequency: number;
}

export interface AlertItem {
  id?: string;
  severity: 'CRITICAL' | 'WARNING' | 'INFO';
  category: string;
  title: string;
  message: string;
  actual_value?: number | null;
  threshold_value?: number | null;
  source_refs?: Record<string, any>;
}

export interface ActionItem {
  id?: string;
  title: string;
  description: string;
  assigned_role: string;
  priority: 'P1_URGENT' | 'P2_HIGH' | 'P3_NORMAL';
  verification_method?: string;
  status?: string;
}

export interface OrderRisk {
  order_no: string;
  customer_name?: string;
  product_code: string;
  order_qty: number;
  delivered_qty: number;
  planned_delivery_date: string;
  delay_days: number;
  risk_level: 'CRITICAL' | 'WARNING' | 'INFO' | 'ON_TRACK';
  risk_reason: string;
}

export interface DailyBriefingReport {
  id: string;
  report_date: string;
  title: string;
  generated_at: string;
  executive_summary: string;
  ai_narrative?: string | null;
  overall_attainment_pct: number | null;
  overall_scrap_pct: number | null;
  overall_downtime_pct: number | null;
  total_planned_qty: number | null;
  total_actual_qty: number | null;
  total_scrap_qty: number | null;
  total_downtime_min: number | null;
  kpis: KpiItem[];
  machine_performances: MachinePerformance[];
  shift_performances: ShiftPerformance[];
  downtime_causes: DowntimeCause[];
  alerts: AlertItem[];
  order_risks: OrderRisk[];
  priorities: ActionItem[];
  data_quality_notes: {
    score_pct?: number;
    status?: string;
    notes?: string[];
  };
}

export interface ReportSummary {
  id: string;
  report_date: string;
  title: string;
  overall_attainment_pct: number | null;
  overall_scrap_pct: number | null;
  overall_downtime_pct: number | null;
  critical_alerts_count: number;
  open_actions_count: number;
  generated_at: string;
}

export interface FileInspectResponse {
  file_name: string;
  file_size_bytes: number;
  detected_type: string;
  detected_sheets: string[];
  columns_found: string[];
  suggested_mappings: Record<string, string>;
  total_preview_rows: number;
  preview_data: Record<string, any>[];
}

export interface ThresholdSettings {
  min_attainment_pct: number;
  warning_attainment_pct: number;
  max_scrap_pct: number;
  warning_scrap_pct: number;
  max_unplanned_downtime_min: number;
  chronic_downtime_count: number;
  ai_enabled: boolean;
  ai_provider?: 'INTERNAL' | 'OPENAI' | 'OLLAMA';
  openai_model: string;
  openai_api_key?: string | null;
  local_llm_url?: string | null;
}

export interface ErpConnectionConfig {
  erp_type: 'DEMO_SIMULATOR' | 'LOGO' | 'MIKRO' | 'NETSIS' | 'GENERIC_SQL';
  connection_string?: string;
  production_view?: string;
  downtime_view?: string;
  orders_view?: string;
}

export interface SmtpConfig {
  enabled: boolean;
  smtp_server: string;
  smtp_port: number;
  use_tls: boolean;
  use_ssl: boolean;
  username: string;
  password?: string;
  sender_email: string;
  sender_name: string;
  recipients: string[];
}

export interface AutomationStatus {
  is_running: boolean;
  job_enabled: boolean;
  run_time: string;
  next_run_time?: string | null;
  auto_erp_sync: boolean;
  erp_type: string;
  auto_email: boolean;
  last_run_at?: string | null;
  last_run_status?: string | null;
  last_run_log?: string | null;
}

export interface ShiftDefinitionDto {
  id: number;
  name: string;
  start_time: string;
  end_time: string;
  is_night_shift: boolean;
}

export interface CalendarConfigDto {
  work_saturday: boolean;
  work_sunday: boolean;
  shifts: ShiftDefinitionDto[];
  fixed_holidays: string[];
  custom_holidays: string[];
}
