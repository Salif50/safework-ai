import type { Translate } from "./types";

export const api = "/api/v1";
export const settingsKey = "safework";
export const soundKey = settingsKey + ":incident-sound";
export const voiceKey = settingsKey + ":voice-alerts";

let audio: AudioContext | undefined;
let lastSound = 0;
let lastSpoken = 0;

export function speakText(text: string, language: string, force = false) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  if (!force && !localStorage.getItem(voiceKey)) return;
  const now = Date.now();
  if (!force && now - lastSpoken < 4500) return;
  lastSpoken = now;
  try {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = language === "en" ? "en-US" : "fr-FR";
    utterance.rate = 1.02;
    window.speechSynthesis.speak(utterance);
  } catch {
    // Ignore browser speech synthesis restrictions
  }
}

export function enableAudio() {
  if (!localStorage.getItem(soundKey) || !window.AudioContext) return;
  audio ??= new AudioContext();
  void audio.resume().catch(() => undefined);
}

export function playIncidentSound(force = false) {
  if (!force && !localStorage.getItem(soundKey)) return;
  if (!window.AudioContext) return;
  audio ??= new AudioContext();
  if (audio.state !== "running") {
    void audio.resume().catch(() => undefined);
  }
  const time = audio.currentTime;
  if (!force && lastSound && time - lastSound < 4) return;
  lastSound = time;
  const oscillator = audio.createOscillator();
  const volume = audio.createGain();
  oscillator.type = "triangle";
  oscillator.frequency.setValueAtTime(640, time);
  oscillator.frequency.setValueAtTime(520, time + 0.14);
  volume.gain.setValueAtTime(0.08, time);
  volume.gain.exponentialRampToValueAtTime(0.001, time + 0.32);
  oscillator.connect(volume).connect(audio.destination);
  oscillator.start(time);
  oscillator.stop(time + 0.34);
}

export async function request<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(api + path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : Array.isArray(body?.detail) && body.detail[0]?.msg
          ? String(body.detail[0].msg)
          : response.statusText;
    throw new Error(detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json();
}

export async function requestWithTotal<T>(
  path: string,
): Promise<{ data: T; total: number }> {
  const response = await fetch(api + path);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : Array.isArray(body?.detail) && body.detail[0]?.msg
          ? String(body.detail[0].msg)
          : response.statusText;
    throw new Error(detail);
  }
  const total = Number(response.headers.get("X-Total-Count") ?? "0");
  return { data: await response.json(), total };
}

export function json(method: string, value: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}

export function formatBytes(bytes?: number | null): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDuration(seconds?: number | null): string {
  if (seconds == null || !Number.isFinite(seconds)) return "—";
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return `${mins}m ${secs}s`;
}

export function formatPercent(value?: number | null): string {
  if (value == null || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(value);
}

export function observationLabel(state: string, t: Translate): string {
  return (
    {
      COMPLIANT: t("Conforme", "Compliant"),
      NON_COMPLIANT: t("Non conforme", "Non-compliant"),
      UNKNOWN: t("Indéterminé", "Indeterminate"),
      PENDING: t("En vérification", "Pending check"),
      RUNNING: t("Analyse en cours", "Running"),
      COMPLETED: t("Terminé", "Completed"),
      STOPPED: t("Arrêté", "Stopped"),
      CANCELLED: t("Annulé", "Cancelled"),
      FAILED: t("Échec", "Failed"),
      OPEN: t("Ouvert", "Open"),
      ACKNOWLEDGED: t("Pris en charge", "Acknowledged"),
      RESOLVED: t("Résolu", "Resolved"),
      FALSE_POSITIVE: t("Faux positif", "False positive"),
      ARCHIVED: t("Archivé", "Archived"),
      CRITICAL: t("Critique", "Critical"),
      WARNING: t("Avertissement", "Warning"),
      INFO: t("Info", "Info"),
      evaluated: t("Évalué", "Evaluated"),
      provisional: t("Intermédiaire", "Provisional"),
      smoke: t("Smoke test", "Smoke test"),
    }[state] ?? state
  );
}

export function equipmentStateLabel(state: string, t: Translate): string {
  return (
    {
      PRESENT: t("Porté", "Worn"),
      ABSENT: t("Absent", "Missing"),
      NOT_VISIBLE: t("Non visible", "Not visible"),
      UNCERTAIN: t("Incertain", "Uncertain"),
    }[state] ?? state
  );
}

export function equipmentLabel(name: string, t: Translate): string {
  return (
    {
      helmet: t("Casque", "Helmet"),
      vest: t("Gilet", "Vest"),
      gloves: t("Gants", "Gloves"),
      boots: t("Chaussures", "Boots"),
      goggles: t("Lunettes", "Goggles"),
      forklift: t("Chariot", "Forklift"),
      forklift_proximity: t("Proximité chariot", "Forklift proximity"),
      zone_intrusion: t("Intrusion zone", "Zone intrusion"),
    }[name] ?? name
  );
}

export function stageLabel(stage: string | null | undefined, t: Translate): string {
  return (
    {
      evaluated: t("Évalué (test réservé)", "Evaluated (reserved test)"),
      provisional: t("Intermédiaire", "Provisional"),
      smoke: t("Smoke test", "Smoke test"),
      configured: t("Configuré localement", "Locally configured"),
    }[stage ?? ""] ?? (stage || "—")
  );
}
