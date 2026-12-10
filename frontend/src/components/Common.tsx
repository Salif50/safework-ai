import { useState, type ReactNode } from "react";
import type { Person, Translate } from "../types";
import { equipmentLabel, observationLabel } from "../api";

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
      {people.map((person, index) => (
        <div className="row person-row" key={person.person.track_id ?? index}>
          <div>
            <div className="toolbar">
              <strong>
                {person.person.track_id != null
                  ? `#${person.person.track_id}`
                  : `${t("Personne", "Person")} ${index + 1}`}
              </strong>
              <StatusBadge status={person.state} t={t} />
              <small>{Math.round(person.person.confidence * 100)}%</small>
            </div>
            <div className="equip-tags">
              {Object.entries(person.equipment).map(([key, value]) => (
                <span
                  key={key}
                  className={`equip-tag ${value.state.toLowerCase()}`}
                >
                  {equipmentLabel(key, t)}: {value.state}
                  {value.confidence != null
                    ? ` (${Math.round(value.confidence * 100)}%)`
                    : ""}
                </span>
              ))}
            </div>
          </div>
        </div>
      ))}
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
