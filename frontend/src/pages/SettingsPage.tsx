import { useQuery } from "@tanstack/react-query";
import { Volume2 } from "lucide-react";
import { playIncidentSound, request, speakText, stageLabel } from "../api";
import type { DeviceInfo, Health, SystemInfo, Translate } from "../types";

export function SettingsPage({
  t,
  language,
  setLanguage,
  theme,
  setTheme,
  sound,
  onToggleSound,
  voice,
  onToggleVoice,
  health,
}: {
  t: Translate;
  language: string;
  setLanguage: (lang: string) => void;
  theme: string;
  setTheme: (theme: string) => void;
  sound: boolean;
  onToggleSound: (enabled: boolean) => void;
  voice: boolean;
  onToggleVoice: (enabled: boolean) => void;
  health?: Health;
}) {
  const sysInfo = useQuery({
    queryKey: ["system-info"],
    queryFn: () => request<SystemInfo>("/system/info"),
  });
  const devices = useQuery({
    queryKey: ["system-devices"],
    queryFn: () => request<DeviceInfo>("/system/devices"),
  });

  return (
    <>
      <section className="panel">
        <h2>{t("Préférences de l’interface", "Interface preferences")}</h2>
        <div className="controls-grid">
          <label>
            {t("Langue", "Language")}
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value === "en" ? "en" : "fr")}
            >
              <option value="fr">Français</option>
              <option value="en">English</option>
            </select>
          </label>
          <label>
            {t("Thème", "Theme")}
            <select value={theme} onChange={(e) => setTheme(e.target.value)}>
              <option value="system">{t("Système", "System")}</option>
              <option value="light">{t("Clair", "Light")}</option>
              <option value="dark">{t("Sombre", "Dark")}</option>
            </select>
          </label>
          <div className="toolbar">
            <label className="check">
              <input
                type="checkbox"
                checked={sound}
                onChange={(e) => onToggleSound(e.target.checked)}
              />
              {t("Alertes sonores", "Audible alerts")}
            </label>
            <button
              type="button"
              className="secondary"
              onClick={() => playIncidentSound(true)}
            >
              <Volume2 size={15} /> {t("Tester bip", "Test beep")}
            </button>
          </div>
          <div className="toolbar">
            <label className="check">
              <input
                type="checkbox"
                checked={voice}
                onChange={(e) => onToggleVoice(e.target.checked)}
              />
              {t("Annonces vocales en direct (FR/EN)", "Live voice alerts (FR/EN)")}
            </label>
            <button
              type="button"
              className="secondary"
              onClick={() =>
                speakText(
                  t(
                    "SafeWork AI actif. Les annonces vocales de sécurité sont opérationnelles en français.",
                    "SafeWork AI active. Voice safety announcements are enabled in English.",
                  ),
                  language,
                  true,
                )
              }
            >
              <Volume2 size={15} /> {t("Tester voix", "Test voice")}
            </button>
          </div>
        </div>
      </section>

      <section className="panel">
        <h2>{t("Environnement local et services", "Local environment & services")}</h2>
        <div className="row">
          <span>PostgreSQL</span>
          <strong>
            {health?.database
              ? t("Connecté", "Connected")
              : t("Indisponible", "Unavailable")}
          </strong>
        </div>
        <div className="row">
          <span>{t("Modèle actif", "Active model")}</span>
          <strong>
            {health?.weights_available
              ? `${health.model} (${stageLabel(health.stage, t)})`
              : t("Aucun modèle chargé", "No model loaded")}
          </strong>
        </div>
        <div className="row">
          <span>{t("Accélération matérielle", "Hardware acceleration")}</span>
          <strong>
            {devices.data
              ? `MPS: ${devices.data.mps ? "OK" : "No"} · CUDA: ${devices.data.cuda ? "OK" : "No"} · Active: ${devices.data.selected.toUpperCase()}`
              : "—"}
          </strong>
        </div>
        <div className="row">
          <span>{t("Système / Python", "System / Python")}</span>
          <strong>
            {sysInfo.data
              ? `${sysInfo.data.system} ${sysInfo.data.architecture} · Python ${sysInfo.data.python}`
              : "—"}
          </strong>
        </div>
        <div className="row">
          <span>{t("Rétention locale des médias", "Local media retention")}</span>
          <strong>
            {sysInfo.data
              ? `${sysInfo.data.retention_days} ${t("jours", "days")} · max upload ${sysInfo.data.max_upload_mb} MB`
              : "—"}
          </strong>
        </div>
        <p className="muted note">
          {t(
            "Traitement 100 % local sans envoi vers une API externe et sans reconnaissance faciale ou biométrique.",
            "100% local processing with no external AI API transmission and no facial or biometric recognition.",
          )}
        </p>
      </section>
    </>
  );
}
