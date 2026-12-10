import { useState, type ReactNode } from "react";
import type { Person, Translate } from "../types";
import { equipmentLabel, equipmentStateLabel, observationLabel } from "../api";

export function Message({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <div
      className={error ? "message error" : "message"}
      role={error ? "alert" : "status"}
    >
      {children}
    </div>
  );
}

export function StatusBadge({
  status,
  t,
}: {
  status: string;
  t?: Translate;
}) {
  const tone =
    {
      COMPLIANT: "good",
      COMPLETED: "good",
      RESOLVED: "good",
      evaluated: "good",
      NON_COMPLIANT: "bad",
      FAILED: "bad",
      OPEN: "bad",
      CRITICAL: "bad",
      PENDING: "warn",
      RUNNING: "warn",
      ACKNOWLEDGED: "warn",
      WARNING: "warn",
      provisional: "warn",
      UNKNOWN: "neutral",
      CANCELLED: "neutral",
      STOPPED: "neutral",
      FALSE_POSITIVE: "neutral",
      INFO: "neutral",
      smoke: "neutral",
    }[status] ?? "neutral";
  const label = t ? observationLabel(status, t) : status;
  return <span className={`badge ${tone}`}>{label}</span>;
}

export const PPE_COLOR_MAP: Record<string, string> = {
  helmet: "#0ea5e9",
  vest: "#16a34a",
  gloves: "#9333ea",
  boots: "#d97706",
  goggles: "#0d9488",
  forklift: "#ea580c",
  absent: "#dc2626",
};

const CORE_PPE_ORDER = ["helmet", "vest", "gloves", "boots", "goggles"] as const;

export function PpeColorLegend({
  counts,
  t,
}: {
  counts?: Record<string, number>;
  t: Translate;
}) {
  return (
    <div className="ppe-legend" aria-label={t("Légende des couleurs EPI", "PPE color legend")}>
      {CORE_PPE_ORDER.map((eq) => {
        const count = counts?.[eq];
        return (
          <span className="ppe-chip" key={eq}>
            <span
              className="ppe-dot"
              style={{ backgroundColor: PPE_COLOR_MAP[eq] }}
            />
            {equipmentLabel(eq, t)}
            {count != null && count > 0 ? <b>{count}</b> : null}
          </span>
        );
      })}
      <span className="ppe-chip">
        <span
          className="ppe-dot"
          style={{ backgroundColor: PPE_COLOR_MAP.absent }}
        />
        {t("Absent / Alerte", "Missing / Alert")}
      </span>
    </div>
  );
}

function summarizePersonSentence(person: Person, t: Translate): string {
  const combined = { ...(person.observed ?? {}), ...person.equipment };
  const missing = Object.entries(person.equipment)
    .filter(([, v]) => v.state === "ABSENT")
    .map(([k]) => equipmentLabel(k, t));
  const worn = CORE_PPE_ORDER.filter(
    (eq) => combined[eq]?.state === "PRESENT",
  ).map((k) => equipmentLabel(k, t));
  const unseen = Object.entries(person.equipment)
    .filter(([, v]) => v.state === "NOT_VISIBLE" || v.state === "UNCERTAIN")
    .map(([k]) => equipmentLabel(k, t));

  if (missing.length > 0) {
    return t(
      `Équipement(s) manquant(s) : ${missing.join(", ")}${worn.length ? ` · Porté(s) : ${worn.join(", ")}` : ""}.`,
      `Missing gear: ${missing.join(", ")}${worn.length ? ` · Worn: ${worn.join(", ")}` : ""}.`,
    );
  }
  if (unseen.length > 0) {
    return t(
      `Non visible / incertain : ${unseen.join(", ")}${worn.length ? ` · Identifié(s) : ${worn.join(", ")}` : ""}.`,
      `Not visible / uncertain: ${unseen.join(", ")}${worn.length ? ` · Identified: ${worn.join(", ")}` : ""}.`,
    );
  }
  if (worn.length > 0) {
    return t(
      `Équipements identifiés et conformes : ${worn.join(", ")}.`,
      `Identified & compliant PPE: ${worn.join(", ")}.`,
    );
  }
  return t("Aucune règle EPI active.", "No active PPE rule.");
}

export function PeopleList({
  people,
  t,
}: {
  people?: Person[];
  t: Translate;
}) {
  if (!people?.length) {
    return (
      <div className="empty">
        {t("Aucune personne détectée", "No detected people")}
      </div>
    );
  }
  return (
    <div className="people-list">
      {people.map((person, index) => {
        const merged: [string, { state: string; confidence: number | null }, boolean][] = [];
        const seen = new Set<string>();
        for (const [key, value] of Object.entries(person.equipment)) {
          merged.push([key, value, true]);
          seen.add(key);
        }
        for (const [key, value] of Object.entries(person.observed ?? {})) {
          if (!seen.has(key)) {
            merged.push([key, value, false]);
            seen.add(key);
          }
        }
        return (
          <div className="row person-row" key={person.person.track_id ?? index}>
            <div>
              <div className="toolbar">
                <strong>
                  {person.person.track_id != null
                    ? `${t("Travailleur", "Worker")} #${person.person.track_id}`
                    : `${t("Travailleur", "Worker")} #${index + 1}`}
                </strong>
                <StatusBadge status={person.state} t={t} />
                <small>{Math.round(person.person.confidence * 100)}%</small>
              </div>
              <small className="block muted">
                {summarizePersonSentence(person, t)}
              </small>
              <div className="equip-tags">
                {merged.map(([key, value, isRequired]) => (
                  <span
                    key={key}
                    className={`equip-tag ${value.state.toLowerCase()}`}
                    title={
                      isRequired
                        ? t("Requis par la règle active", "Required by active rule")
                        : t("Identifié automatiquement", "Automatically detected")
                    }
                  >
                    <span
                      className="ppe-dot"
                      style={{
                        backgroundColor:
                          value.state === "ABSENT"
                            ? PPE_COLOR_MAP.absent
                            : (PPE_COLOR_MAP[key] ?? "#64748b"),
                      }}
                    />
                    {equipmentLabel(key, t)}: {equipmentStateLabel(value.state, t)}
                    {value.confidence != null
                      ? ` (${Math.round(value.confidence * 100)}%)`
                      : ""}
                  </span>
                ))}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function BeforeAfterSlider({
  beforeSrc,
  afterSrc,
  t,
}: {
  beforeSrc: string;
  afterSrc: string;
  t: Translate;
}) {
  const [split, setSplit] = useState(50);
  return (
    <div className="compare-box">
      <div className="compare-stage">
        <img src={afterSrc} alt={t("Résultat annoté", "Annotated result")} />
        <div
          className="compare-overlay"
          style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
        >
          <img src={beforeSrc} alt={t("Image originale", "Original image")} />
        </div>
        <div className="compare-divider" style={{ left: `${split}%` }} />
      </div>
      <label className="compare-control">
        <span>{t("Original", "Original")}</span>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          onChange={(event) => setSplit(Number(event.target.value))}
          aria-label={t("Curseur avant/après", "Before/after slider")}
        />
        <span>{t("Annoté", "Annotated")}</span>
      </label>
    </div>
  );
}
