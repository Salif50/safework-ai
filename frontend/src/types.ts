export type Translate = (fr: string, en: string) => string;

export type Health = {
  database: boolean;
  weights_available: boolean;
  model: string | null;
  stage: string | null;
  device: string;
  active_jobs: number;
  active_training: number;
};

export type SystemInfo = {
  system: string;
  architecture: string;
  python: string;
  retention_days: number;
  max_upload_mb: number;
};

export type DeviceInfo = {
  mps: boolean;
  cuda: boolean;
  selected: string;
};

export type Observations = Record<string, number>;

export type Detection = {
  label: string;
  box: { x1: number; y1: number; x2: number; y2: number };
  confidence: number;
  track_id: number | null;
};

export type Person = {
  state: string;
  person: {
    label: string;
    confidence: number;
    track_id: number | null;
    box: { x1: number; y1: number; x2: number; y2: number };
  };
  equipment: Record<string, { state: string; confidence: number | null }>;
  observed?: Record<string, { state: string; confidence: number | null }>;
};

export type Result = {
  recording?: boolean;
  frames?: number;
  total_frames?: number | null;
  elapsed_seconds?: number;
  eta_seconds?: number | null;
  progress_ratio?: number | null;
  fps?: number;
  latency_ms?: number;
  device?: string;
  imgsz?: number;
  frame_skip?: number;
  blur_faces?: boolean;
  observations?: Observations;
  equipment_counts?: Record<string, number>;
  tracked_people?: number;
  error?: string;
  people?: Person[];
  detections?: Detection[];
  hazards?: {
    kind: string;
    zone?: string | null;
    person_index?: number;
    confidence?: number;
    detail?: string;
  }[];
};

export type IncidentEvidence = {
  id?: string;
  track_id?: number | null;
  person_index?: number | null;
  equipment?: string;
  started_at?: number | null;
  timestamp?: number | null;
  duration?: number;
  confidence?: number;
  observation_type?: "point_in_time" | "temporal_confirmed" | string;
  temporal_tracking?: boolean;
  severity?: "INFO" | "WARNING" | "CRITICAL";
  source?: string;
  model?: string;
  snapshot?: boolean;
  rules_required?: string[];
  threshold?: number;
};

export type Incident = {
  id: string;
  analysis_id: string;
  equipment: string;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED" | "FALSE_POSITIVE" | "ARCHIVED";
  comment: string;
  evidence: IncidentEvidence;
  created_at: string;
  resolved_at: string | null;
  session?: {
    id: string;
    name: string;
    source: string;
    model: string;
  } | null;
};

export type Session = {
  id: string;
  name: string;
  source: string;
  status: string;
  model: string;
  config: Record<string, unknown>;
  created_at: string;
  result: Result;
  progress: Result | null;
  incidents?: Incident[];
  incident_count?: number;
  has_media?: boolean;
};

export type BatchImageResponse = {
  batch_id: string;
  count: number;
  sessions: { id: string; status: string; name: string }[];
};

export type ZoneConfig = {
  name: string;
  polygon: [number, number][];
  required: string[];
  alert_on_entry: boolean;
};

export type ActiveLearningExportItem = {
  export_id: string;
  created_at: string;
  samples: number;
  false_positives: number;
  confirmed_or_resolved: number;
  zip_available: boolean;
  zip_bytes: number;
};

export type ActiveLearningSummary = {
  counts: {
    FALSE_POSITIVE: number;
    RESOLVED: number;
    ACKNOWLEDGED: number;
    OPEN: number;
  };
  exports: ActiveLearningExportItem[];
};

export type SessionMetric = {
  id: string;
  name: string;
  source: string;
  status: string;
  model: string;
  created_at: string;
  frames: number;
  fps: number | null;
  latency_ms: number | null;
  device: string | null;
  tracked_people: number;
  observations: Observations;
};

export type IncidentStats = {
  equipment: Record<string, number>;
  by_status: Record<string, number>;
  daily: { day: string; count: number }[];
};

export type Overview = {
  sources: Record<string, number>;
  sessions: number;
  incidents: number;
  open_incidents: number;
  compliance_rate: number | null;
  indeterminate_ratio: number | null;
  observations: Observations;
  recent: Session[];
  recent_incidents: Incident[];
};

export type NotificationItem = {
  id: string;
  incident_id: string | null;
  analysis_id: string | null;
  kind: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  title: string;
  message: string;
  read: boolean;
  created_at: string;
};

export type NotificationsResponse = {
  items: NotificationItem[];
  unread_count: number;
};

export type SeverityLevel = "INFO" | "WARNING" | "CRITICAL";

export type Rule = {
  required: string[];
  threshold: number;
  confirmation_seconds: number;
  cooldown_seconds: number;
  severity: Record<string, SeverityLevel>;
  blur_faces?: boolean;
  forklift_alerts?: boolean;
  forklift_proximity_ratio?: number;
  class_thresholds?: Record<string, number>;
  zones?: ZoneConfig[];
};

export type SafetyProfileEntry = Rule & {
  id?: string;
  label: string;
  description: string;
  builtin: boolean;
};

export type AnnotationOptions = {
  boxes: boolean;
  scores: boolean;
  classes: boolean;
  tracking: boolean;
  equipment: boolean;
  compliance: boolean;
  blur_faces?: boolean;
};

export type BenchmarkResult = {
  device: string;
  image?: string;
  iterations: number;
  median_ms: number;
  p95_ms: number;
  mean_fps: number;
  measured_at?: string;
};

export type ClassMetric = {
  precision: number;
  recall: number;
  f1: number;
  mAP50: number;
  "mAP50-95": number;
};

export type ModelOption = {
  id: string;
  name: string;
  stage: string;
  experiment?: string | null;
  dataset?: string;
  bytes: number;
  active: boolean;
  sha256?: string | null;
  device?: string;
  classes?: string[];
  image_size?: number;
  metrics?: Record<string, number>;
  test_metrics?: Record<string, number>;
  benchmark?: BenchmarkResult | null;
  created_at?: string;
  updated_at?: string;
};

export type Experiment = {
  name: string;
  created_at: string;
  checkpoint: boolean;
  bytes: number | null;
  epochs_completed: number;
  metrics: Record<string, number>;
  test_metrics: Record<string, number>;
  test_classes: Record<string, ClassMetric>;
  test_speed_ms: Record<string, number> | null;
  benchmark: BenchmarkResult | null;
  config: Record<string, unknown>;
  artifacts: string[];
  is_smoke: boolean;
};

export type TrainingJobItem = {
  id: string;
  experiment: string | null;
  status: string;
  config: Record<string, unknown>;
  metrics: Record<string, number>;
  error: string | null;
  created_at: string;
  finished_at: string | null;
  epochs_completed?: number;
  latest_metrics?: Record<string, number>;
  logs?: string[];
};

export type ToastMessage = {
  id: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  title: string;
  detail?: string;
};
