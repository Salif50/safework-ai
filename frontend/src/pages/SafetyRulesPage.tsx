import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { equipmentLabel, json, request } from "../api";
import { Message } from "../components/Common";
import type {
  Rule,
  SafetyProfileEntry,
  SeverityLevel,
  ToastMessage,
  Translate,
  ZoneConfig,
} from "../types";

const EQUIPMENTS = ["helmet", "vest", "boots", "goggles", "gloves"] as const;
const SEVERITY_KEYS = [
  "helmet",
  "vest",
  "boots",
  "goggles",
  "gloves",
  "forklift_proximity",
  "zone_intrusion",
] as const;
const CLASS_THRESHOLD_KEYS = [
  "helmet",
  "vest",
  "no_helmet",
  "no_vest",
  "no_goggles",
  "goggles",
  "gloves",
  "boots",
  "forklift",
] as const;
const SEVERITIES: SeverityLevel[] = ["INFO", "WARNING", "CRITICAL"];

const ZONE_PRESETS: Record<
  string,
  { fr: string; en: string; polygon: [number, number][] }
> = {
  center: {
    fr: "Zone centrale",
    en: "Center zone",
    polygon: [
      [0.25, 0.25],
      [0.75, 0.25],
      [0.75, 0.8],
      [0.25, 0.8],
    ],
  },
  left: {
    fr: "Moitié gauche",
    en: "Left half",
    polygon: [
      [0.02, 0.05],
      [0.5, 0.05],
      [0.5, 0.95],
      [0.02, 0.95],
    ],
  },
  right: {
    fr: "Moitié droite",
    en: "Right half",
    polygon: [
      [0.5, 0.05],
      [0.98, 0.05],
      [0.98, 0.95],
      [0.5, 0.95],
    ],
  },
  corridor: {
    fr: "Couloir bas (engins)",
    en: "Lower corridor (vehicles)",
    polygon: [
      [0.05, 0.55],
      [0.95, 0.55],
      [0.95, 0.98],
      [0.05, 0.98],
    ],
  },
};

export function SafetyRulesPage({
  t,
  pushToast,
}: {
  t: Translate;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}) {
  const cache = useQueryClient();
  const [selectedProfile, setSelectedProfile] = useState("");
  const [newProfileName, setNewProfileName] = useState("");
  const [newProfileDesc, setNewProfileDesc] = useState("");
  const [zones, setZones] = useState<ZoneConfig[]>([]);
  const [newZoneName, setNewZoneName] = useState("");
  const [newZonePreset, setNewZonePreset] = useState("center");
  const [newZoneAlert, setNewZoneAlert] = useState(true);
  const [newZoneReq, setNewZoneReq] = useState<string[]>([]);

  const values = useQuery({
    queryKey: ["rules"],
    queryFn: () => request<Rule>("/safety-rules"),
  });

  const profiles = useQuery({
    queryKey: ["profiles"],
    queryFn: () =>
      request<Record<string, SafetyProfileEntry>>("/safety-rules/profiles"),
  });

  const activeData: Rule | undefined =
    (selectedProfile ? profiles.data?.[selectedProfile] : undefined) ??
    values.data;

  useEffect(() => {
    if (activeData) {
      setZones(activeData.zones ?? []);
    }
  }, [activeData]);

  const save = useMutation({
    mutationFn: (rule: Rule) => request("/safety-rules", json("PATCH", rule)),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["rules"] });
      pushToast({
        severity: "INFO",
        title: t("Règles enregistrées", "Rules saved"),
      });
    },
  });

  const createProfile = useMutation({
    mutationFn: (payload: {
      name: string;
      description: string;
      config: Rule;
    }) => request("/safety-rules/profiles", json("POST", payload)),
    onSuccess: () => {
      setNewProfileName("");
      setNewProfileDesc("");
      void cache.invalidateQueries({ queryKey: ["profiles"] });
      pushToast({
        severity: "INFO",
        title: t("Profil personnalisé créé", "Custom profile created"),
      });
    },
  });

  const deleteProfile = useMutation({
    mutationFn: (id: string) =>
      request(`/safety-rules/profiles/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedProfile("");
      void cache.invalidateQueries({ queryKey: ["profiles"] });
    },
  });

  function extractFormRule(form: HTMLFormElement): Rule {
    const fields = new FormData(form);
    const severity: Record<string, SeverityLevel> = {};
    for (const eq of SEVERITY_KEYS) {
      severity[eq] = (String(fields.get(`sev_${eq}`)) ||
        (eq === "forklift_proximity" || eq === "zone_intrusion"
          ? "CRITICAL"
          : "WARNING")) as SeverityLevel;
    }
    const class_thresholds: Record<string, number> = {};
    for (const cls of CLASS_THRESHOLD_KEYS) {
      const raw = String(fields.get(`ct_${cls}`) ?? "").trim();
      if (raw !== "") {
        const parsed = Number(raw);
        if (Number.isFinite(parsed) && parsed >= 0.15 && parsed <= 1.0) {
          class_thresholds[cls] = parsed;
        }
      }
    }
    return {
      required: fields.getAll("equipment").map(String),
      threshold: Number(fields.get("threshold")),
      confirmation_seconds: Number(fields.get("confirmation")),
      cooldown_seconds: Number(fields.get("cooldown")),
      severity,
      blur_faces: fields.get("blur_faces") === "on",
      forklift_alerts: fields.get("forklift_alerts") === "on",
      forklift_proximity_ratio: Number(
        fields.get("forklift_proximity_ratio") || 0.35,
      ),
      class_thresholds,
      zones,
    };
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(extractFormRule(event.currentTarget));
  }

  function addZone() {
    const preset = ZONE_PRESETS[newZonePreset] ?? ZONE_PRESETS.center;
    const name =
      newZoneName.trim() ||
      t(`Zone ${zones.length + 1}`, `Zone ${zones.length + 1}`);
    setZones((prev) => [
      ...prev.slice(0, 9),
      {
        name,
        polygon: preset.polygon,
        required: newZoneReq,
        alert_on_entry: newZoneAlert,
      },
    ]);
    setNewZoneName("");
    setNewZoneReq([]);
  }

  const customProfiles = Object.values(profiles.data ?? {}).filter(
    (p) => !p.builtin && p.id,
  );

  return (
    <>
      <section className="panel">
        {(values.error ||
          save.error ||
          createProfile.error ||
          deleteProfile.error) && (
          <Message error>
            {values.error?.message ??
              save.error?.message ??
              createProfile.error?.message ??
              deleteProfile.error?.message}
          </Message>
        )}

        <div className="toolbar">
          <label>
            {t("Profil de départ", "Starting profile")}
            <select
              value={selectedProfile}
              onChange={(event) => setSelectedProfile(event.target.value)}
            >
              <option value="">
                {t("Règle active enregistrée", "Active saved rule")}
              </option>
              {Object.entries(profiles.data ?? {}).map(([key, item]) => (
                <option key={key} value={key}>
                  {item.label}{" "}
                  {item.builtin ? "" : `(${t("Personnalisé", "Custom")})`}
                </option>
              ))}
            </select>
          </label>
        </div>

        <p className="muted note">
          {t(
            "Les profils de sécurité sont des configurations techniques personnalisables et ne constituent pas des normes réglementaires certifiées.",
            "Safety profiles are customizable technical configurations and do not represent certified regulatory standards.",
          )}
        </p>

        {activeData && (
          <form
            key={selectedProfile || "saved"}
            className="form top-gap"
            onSubmit={onSubmit}
          >
            <fieldset>
              <legend>
                {t(
                  "Équipements obligatoires & sévérité",
                  "Required PPE & severity",
                )}
              </legend>
              {EQUIPMENTS.map((eq) => (
                <div className="rule-row" key={eq}>
                  <label className="check">
                    <input
                      type="checkbox"
                      name="equipment"
                      value={eq}
                      defaultChecked={activeData.required.includes(eq)}
                    />
                    {equipmentLabel(eq, t)}
                  </label>
                  <select
                    name={`sev_${eq}`}
                    aria-label={`${eq} severity`}
                    defaultValue={activeData.severity?.[eq] ?? "WARNING"}
                  >
                    {SEVERITIES.map((lvl) => (
                      <option key={lvl} value={lvl}>
                        {lvl}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
              {(["forklift_proximity", "zone_intrusion"] as const).map((hz) => (
                <div className="rule-row" key={hz}>
                  <span>{equipmentLabel(hz, t)}</span>
                  <select
                    name={`sev_${hz}`}
                    aria-label={`${hz} severity`}
                    defaultValue={activeData.severity?.[hz] ?? "CRITICAL"}
                  >
                    {SEVERITIES.map((lvl) => (
                      <option key={lvl} value={lvl}>
                        {lvl}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </fieldset>

            <div className="controls-grid">
              <label>
                {t("Seuil de confiance global", "Global confidence threshold")}
                <input
                  type="number"
                  required
                  name="threshold"
                  min="0.15"
                  max="1"
                  step="0.01"
                  defaultValue={activeData.threshold}
                />
              </label>
              <label>
                {t("Confirmation (secondes)", "Confirmation (seconds)")}
                <input
                  type="number"
                  required
                  name="confirmation"
                  min="0"
                  max="60"
                  step="0.5"
                  defaultValue={activeData.confirmation_seconds}
                />
              </label>
              <label>
                {t("Cooldown des alertes (s)", "Alert cooldown (s)")}
                <input
                  type="number"
                  required
                  name="cooldown"
                  min="0"
                  max="300"
                  step="1"
                  defaultValue={activeData.cooldown_seconds ?? 10}
                />
              </label>
              <label>
                {t(
                  "Rayon proximité chariot (ratio)",
                  "Forklift proximity ratio",
                )}
                <input
                  type="number"
                  name="forklift_proximity_ratio"
                  min="0.05"
                  max="2"
                  step="0.05"
                  defaultValue={activeData.forklift_proximity_ratio ?? 0.35}
                />
              </label>
            </div>

            <div className="toolbar">
              <label className="check">
                <input
                  type="checkbox"
                  name="blur_faces"
                  defaultChecked={Boolean(activeData.blur_faces)}
                />
                {t(
                  "Floutage RGPD automatique des visages (images, vidéos, live & captures)",
                  "Automatic GDPR face blur (images, videos, live & snapshots)",
                )}
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  name="forklift_alerts"
                  defaultChecked={activeData.forklift_alerts ?? true}
                />
                {t(
                  "Alertes de proximité homme–chariot élévateur",
                  "Worker–forklift proximity alerts",
                )}
              </label>
            </div>

            <details>
              <summary>
                {t(
                  "Seuils de confiance par classe (optionnel — ex. abaisser no_goggles à 0.30)",
                  "Per-class confidence thresholds (optional — e.g. lower no_goggles to 0.30)",
                )}
              </summary>
              <div className="controls-grid top-gap">
                {CLASS_THRESHOLD_KEYS.map((cls) => (
                  <label key={cls}>
                    {cls}
                    <input
                      type="number"
                      name={`ct_${cls}`}
                      min="0.15"
                      max="1"
                      step="0.01"
                      placeholder={String(activeData.threshold)}
                      defaultValue={activeData.class_thresholds?.[cls] ?? ""}
                    />
                  </label>
                ))}
              </div>
            </details>

            <fieldset>
              <legend>
                {t(
                  "Zones de danger (ROI) — périmètres interdits ou EPI renforcés",
                  "Danger zones (ROI) — exclusion areas or extra PPE",
                )}
              </legend>
              <div className="columns">
                <div>
                  <div className="controls-grid">
                    <label>
                      {t("Nom de la zone", "Zone name")}
                      <input
                        type="text"
                        maxLength={80}
                        placeholder={t("Ex: Zone grue", "e.g. Crane bay")}
                        value={newZoneName}
                        onChange={(e) => setNewZoneName(e.target.value)}
                      />
                    </label>
                    <label>
                      {t("Géométrie", "Geometry")}
                      <select
                        value={newZonePreset}
                        onChange={(e) => setNewZonePreset(e.target.value)}
                      >
                        {Object.entries(ZONE_PRESETS).map(([k, v]) => (
                          <option key={k} value={k}>
                            {t(v.fr, v.en)}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <div className="toolbar top-gap">
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={newZoneAlert}
                        onChange={(e) => setNewZoneAlert(e.target.checked)}
                      />
                      {t("Zone interdite (alerte entrée)", "Restricted (entry alert)")}
                    </label>
                  </div>
                  <div className="toolbar top-gap">
                    <small className="muted">
                      {t("EPI additionnels dans cette zone :", "Extra PPE in zone:")}
                    </small>
                    {EQUIPMENTS.map((eq) => (
                      <label className="check" key={eq}>
                        <input
                          type="checkbox"
                          checked={newZoneReq.includes(eq)}
                          onChange={(e) =>
                            setNewZoneReq((prev) =>
                              e.target.checked
                                ? [...prev, eq]
                                : prev.filter((item) => item !== eq),
                            )
                          }
                        />
                        {equipmentLabel(eq, t)}
                      </label>
                    ))}
                  </div>
                  <div className="toolbar top-gap">
                    <button
                      type="button"
                      className="secondary"
                      onClick={addZone}
                    >
                      <Plus size={14} /> {t("Ajouter la zone", "Add zone")}
                    </button>
                  </div>

                  {zones.length > 0 && (
                    <div className="top-gap">
                      {zones.map((z, idx) => (
                        <div className="row" key={`${z.name}-${idx}`}>
                          <div>
                            <strong>{z.name}</strong>
                            <small className="block">
                              {z.alert_on_entry
                                ? t("Alerte entrée active", "Entry alert enabled")
                                : t("Contrôle EPI renforcé", "Extra PPE enforcement")}
                              {z.required.length > 0
                                ? ` · +${z.required.join(", ")}`
                                : ""}
                            </small>
                          </div>
                          <button
                            type="button"
                            className="secondary"
                            onClick={() =>
                              setZones((prev) =>
                                prev.filter((_, i) => i !== idx),
                              )
                            }
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <svg
                    viewBox="0 0 100 62"
                    style={{
                      width: "100%",
                      borderRadius: "8px",
                      border: "1px solid var(--border)",
                      background: "var(--surface-2, rgba(148,163,184,0.1))",
                    }}
                  >
                    <text
                      x="50"
                      y="33"
                      textAnchor="middle"
                      fontSize="4"
                      fill="currentColor"
                      opacity="0.45"
                    >
                      {t("Aperçu cadre caméra (0..1)", "Camera frame preview (0..1)")}
                    </text>
                    {zones.map((z, idx) => {
                      const pts = z.polygon
                        .map(([x, y]) => `${(x * 100).toFixed(1)},${(y * 62).toFixed(1)}`)
                        .join(" ");
                      const stroke = z.alert_on_entry ? "#dc2626" : "#d97706";
                      const fill = z.alert_on_entry
                        ? "rgba(220,38,38,0.22)"
                        : "rgba(217,119,6,0.20)";
                      return (
                        <g key={`${z.name}-${idx}`}>
                          <polygon
                            points={pts}
                            fill={fill}
                            stroke={stroke}
                            strokeWidth="0.9"
                          />
                          <text
                            x={z.polygon[0][0] * 100 + 2}
                            y={z.polygon[0][1] * 62 + 5}
                            fontSize="3.8"
                            fill={stroke}
                            fontWeight="600"
                          >
                            {z.name}
                          </text>
                        </g>
                      );
                    })}
                  </svg>
                </div>
              </div>
            </fieldset>

            <div className="toolbar">
              <button disabled={save.isPending}>
                {t("Appliquer comme règle active", "Apply as active rule")}
              </button>
              {save.isSuccess && (
                <span role="status" className="muted">
                  {t("Règles enregistrées", "Rules saved")}
                </span>
              )}
            </div>
          </form>
        )}
      </section>

      <section className="panel">
        <h2>{t("Profils personnalisés", "Custom profiles")}</h2>
        <form
          className="toolbar"
          onSubmit={(e) => {
            e.preventDefault();
            if (!newProfileName.trim() || !values.data) return;
            createProfile.mutate({
              name: newProfileName.trim(),
              description: newProfileDesc.trim(),
              config: values.data,
            });
          }}
        >
          <input
            type="text"
            required
            minLength={2}
            maxLength={80}
            placeholder={t("Nom du profil (ex: Zone Grue)", "Profile name")}
            value={newProfileName}
            onChange={(e) => setNewProfileName(e.target.value)}
          />
          <input
            type="text"
            maxLength={400}
            placeholder={t(
              "Description (optionnelle)",
              "Description (optional)",
            )}
            value={newProfileDesc}
            onChange={(e) => setNewProfileDesc(e.target.value)}
          />
          <button disabled={createProfile.isPending || !values.data}>
            <Plus size={15} />{" "}
            {t(
              "Sauvegarder la règle active en profil",
              "Save active rule as profile",
            )}
          </button>
        </form>

        <div className="top-gap">
          {customProfiles.length === 0 ? (
            <div className="empty">
              {t("Aucun profil personnalisé", "No custom profiles yet")}
            </div>
          ) : (
            customProfiles.map((item) => (
              <div className="row" key={item.id}>
                <div>
                  <strong>{item.label}</strong>
                  <small className="block">
                    {item.description || item.required.join(", ")} ·{" "}
                    {t("Seuil", "Threshold")}{" "}
                    {Math.round(item.threshold * 100)}%
                  </small>
                </div>
                <button
                  className="secondary"
                  disabled={deleteProfile.isPending}
                  onClick={() => item.id && deleteProfile.mutate(item.id)}
                  aria-label={t("Supprimer", "Delete")}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))
          )}
        </div>
      </section>
    </>
  );
}
