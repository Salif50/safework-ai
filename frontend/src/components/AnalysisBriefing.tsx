import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  HelpCircle,
  Loader2,
  ShieldAlert,
  Volume2,
} from "lucide-react";
import { useState } from "react";
import { equipmentLabel, formatDuration, speakText } from "../api";
import type { Incident, Result, Translate } from "../types";

type VerdictTone = "danger" | "warn" | "good" | "info" | "neutral";

function recommendationFor(key: string, t: Translate): string {
  const map: Record<string, [string, string]> = {
    helmet: [
      "Exiger immédiatement le port du casque de sécurité (risque critique de choc crânien).",
      "Immediately enforce safety helmet wear (critical head-injury risk).",
    ],
    vest: [
      "Rappeler le port du gilet haute visibilité pour assurer la visibilité en zone de circulation.",
      "Require high-visibility vest wear to maintain visibility around site traffic.",
    ],
    goggles: [
      "Faire porter des lunettes de protection dans cette zone exposée aux projections.",
      "Require protective safety goggles in this area exposed to debris or splashes.",
    ],
    gloves: [
      "Fournir et vérifier le port de gants de protection adaptés à la manipulation.",
      "Provide and verify task-appropriate protective gloves.",
    ],
    boots: [
      "Vérifier le port de chaussures de sécurité renforcées.",
      "Verify reinforced safety boots are worn.",
    ],
    forklift_proximity: [
      "ARRÊT IMMÉDIAT : rétablir la distance de sécurité entre piétons et chariot élévateur.",
      "IMMEDIATE STOP: restore safe pedestrian-to-forklift separation distance.",
    ],
    zone_intrusion: [
      "Évacuer immédiatement la zone interdite et contrôler le balisage d’accès.",
      "Evacuate the restricted danger zone immediately and inspect access barriers.",
    ],
  };
  const entry = map[key];
  return entry
    ? t(entry[0], entry[1])
    : t(
        `Contrôler l’équipement « ${equipmentLabel(key, t)} » sur la zone analysée.`,
        `Inspect "${equipmentLabel(key, t)}" compliance in the analyzed area.`,
      );
}

export function buildAnalysisSummary({
  source,
  status,
  result,
  incidents,
  t,
}: {
  source: string;
  status?: string;
  result?: Result | null;
  incidents?: Incident[];
  t: Translate;
}): {
  tone: VerdictTone;
  badge: string;
  headline: string;
  detail: string;
  recommendations: string[];
  speechText: string;
  copyText: string;
} {
  const people = result?.people ?? [];
  const hazards = result?.hazards ?? [];
  const recordedIncidents = incidents ?? [];
  const totalPeople = people.length;
  const compliant = people.filter((p) => p.state === "COMPLIANT").length;
  const nonCompliant = people.filter((p) => p.state === "NON_COMPLIANT").length;
  const pending = people.filter((p) => p.state === "PENDING").length;
  const unknown = people.filter((p) => p.state === "UNKNOWN").length;

  // Aggregate missing PPE from current frame + recorded incidents
  const missingCounts: Record<string, number> = {};
  for (const person of people) {
    for (const [eq, ev] of Object.entries(person.equipment)) {
      if (ev.state === "ABSENT") {
        missingCounts[eq] = (missingCounts[eq] ?? 0) + 1;
      }
    }
  }
  for (const inc of recordedIncidents) {
    if (
      inc.status !== "FALSE_POSITIVE" &&
      inc.status !== "ARCHIVED" &&
      !(inc.equipment in missingCounts)
    ) {
      missingCounts[inc.equipment] = (missingCounts[inc.equipment] ?? 0) + 1;
    }
  }
  for (const hz of hazards) {
    missingCounts[hz.kind] = (missingCounts[hz.kind] ?? 0) + 1;
  }

  const missingSummary = Object.entries(missingCounts)
    .map(([key, count]) => `${count}× ${equipmentLabel(key, t)}`)
    .join(", ");

  const hasSpatialDanger =
    hazards.length > 0 ||
    recordedIncidents.some(
      (i) =>
        i.equipment === "forklift_proximity" || i.equipment === "zone_intrusion",
    );

  const recommendations: string[] = [];
  for (const key of Object.keys(missingCounts)) {
    recommendations.push(recommendationFor(key, t));
  }
  if (totalPeople > 0 && unknown >= Math.ceil(totalPeople / 2)) {
    recommendations.push(
      t(
        "Conseil prise de vue : améliorez l’éclairage, rapprochez la caméra ou ajustez l’angle pour rendre tous les EPI visibles.",
        "Camera tip: improve lighting, move closer, or adjust the camera angle so all PPE stays clearly visible.",
      ),
    );
  }

  // 1. FAILED
  if (status === "FAILED" || result?.error) {
    const errText =
      result?.error ??
      t("Une erreur technique a interrompu le traitement.", "A technical error interrupted processing.");
    const headline = t("Analyse interrompue", "Analysis interrupted");
    return {
      tone: "danger",
      badge: t("Erreur", "Error"),
      headline,
      detail: errText,
      recommendations: [
        t(
          "Vérifiez le format du média, l’accès caméra/RTSP et la disponibilité du modèle IA.",
          "Check media format, camera/RTSP permissions, and AI model availability.",
        ),
      ],
      speechText: `${headline}. ${errText}`,
      copyText: `[SafeWork AI] ${headline}\n${errText}`,
    };
  }

  // 2. RUNNING (live / video / image in progress)
  if (status === "RUNNING") {
    const pct =
      result?.progress_ratio != null
        ? Math.round(result.progress_ratio * 100)
        : null;
    const isStream = source === "live" || source === "rtsp";
    if (hasSpatialDanger) {
      const headline = t(
        "DANGER CRITIQUE EN DIRECT — Proximité chariot ou intrusion en zone interdite !",
        "LIVE CRITICAL DANGER — Forklift proximity or restricted zone intrusion!",
      );
      const detail = t(
        `Surveillance active (${result?.fps ? `${result.fps.toFixed(1)} FPS` : "temps réel"}) · ${totalPeople} personne(s) dans le champ · ${missingSummary}.`,
        `Active monitoring (${result?.fps ? `${result.fps.toFixed(1)} FPS` : "real-time"}) · ${totalPeople} worker(s) in view · ${missingSummary}.`,
      );
      return {
        tone: "danger",
        badge: t("Danger critique", "Critical danger"),
        headline,
        detail,
        recommendations,
        speechText: `${headline} ${recommendations[0] ?? ""}`,
        copyText: `[SafeWork AI] ${headline}\n${detail}`,
      };
    }
    if (nonCompliant > 0 || recordedIncidents.length > 0) {
      const headline = isStream
        ? t(
            `Alerte en direct — ${nonCompliant || recordedIncidents.length} non-conformité(s) EPI détectée(s)`,
            `Live alert — ${nonCompliant || recordedIncidents.length} PPE non-compliance(s) detected`,
          )
        : t(
            `Analyse en cours${pct != null ? ` (${pct} %)` : ""} — violations EPI détectées`,
            `Analysis running${pct != null ? ` (${pct}%)` : ""} — PPE violations detected`,
          );
      const detail = t(
        `${totalPeople} travailleur(s) visible(s) · ${compliant} conforme(s), ${nonCompliant} non conforme(s) · Détecté : ${missingSummary || "EPI manquant"}.`,
        `${totalPeople} visible worker(s) · ${compliant} compliant, ${nonCompliant} non-compliant · Detected: ${missingSummary || "missing PPE"}.`,
      );
      return {
        tone: "danger",
        badge: t("Alerte active", "Active alert"),
        headline,
        detail,
        recommendations,
        speechText: `${headline}. ${missingSummary}.`,
        copyText: `[SafeWork AI] ${headline}\n${detail}`,
      };
    }
    if (pending > 0) {
      const headline = t(
        `Vérification temporelle en cours — ${pending} travailleur(s) en attente de confirmation`,
        `Temporal verification running — ${pending} worker(s) pending confirmation`,
      );
      const detail = t(
        "Une absence potentielle d’EPI a été repérée. Le filtre temporel vérifie sa persistance avant de déclencher un incident.",
        "A potential missing PPE item was spotted. The temporal filter is verifying persistence before creating an incident.",
      );
      return {
        tone: "warn",
        badge: t("Vérification", "Verifying"),
        headline,
        detail,
        recommendations,
        speechText: headline,
        copyText: `[SafeWork AI] ${headline}\n${detail}`,
      };
    }
    const headline = isStream
      ? t(
          totalPeople > 0
            ? `Surveillance en direct active — ${totalPeople} travailleur(s) suivi(s), aucune violation confirmée`
            : "Surveillance en direct active — en attente de travailleurs dans le champ",
          totalPeople > 0
            ? `Live monitoring active — ${totalPeople} worker(s) tracked, no confirmed violations`
            : "Live monitoring active — waiting for workers in frame",
        )
      : t(
          `Analyse IA en cours${pct != null ? ` — ${pct} %` : "…"}`,
          `AI analysis in progress${pct != null ? ` — ${pct}%` : "…"}`,
        );
    const detail =
      source === "video" && result?.eta_seconds != null
        ? t(
            `${result.frames ?? 0}${result.total_frames ? ` / ${result.total_frames}` : ""} frames traitées · Temps restant estimé : ${formatDuration(result.eta_seconds)}.`,
            `${result.frames ?? 0}${result.total_frames ? ` / ${result.total_frames}` : ""} frames processed · Estimated remaining: ${formatDuration(result.eta_seconds)}.`,
          )
        : t(
            `Inférence locale sur ${(result?.device ?? "auto").toUpperCase()}${result?.fps ? ` à ${result.fps.toFixed(1)} FPS` : ""}.`,
            `Local inference on ${(result?.device ?? "auto").toUpperCase()}${result?.fps ? ` at ${result.fps.toFixed(1)} FPS` : ""}.`,
          );
    return {
      tone: "info",
      badge: t("En cours", "Running"),
      headline,
      detail,
      recommendations,
      speechText: headline,
      copyText: `[SafeWork AI] ${headline}\n${detail}`,
    };
  }

  // 3. COMPLETED / STOPPED — Spatial Danger first
  if (hasSpatialDanger) {
    const headline = t(
      `DANGER CRITIQUE — Risque spatial détecté (${missingSummary})`,
      `CRITICAL DANGER — Spatial hazard detected (${missingSummary})`,
    );
    const detail = t(
      `${recordedIncidents.length} incident(s) enregistré(s) sur cette analyse. Intervention HSE immédiate recommandée.`,
      `${recordedIncidents.length} incident(s) recorded in this analysis. Immediate HSE intervention recommended.`,
    );
    return {
      tone: "danger",
      badge: t("Danger critique", "Critical danger"),
      headline,
      detail,
      recommendations,
      speechText: `${headline}. ${recommendations.join(" ")}`,
      copyText: `[SafeWork AI] ${headline}\n${detail}\n- ${recommendations.join("\n- ")}`,
    };
  }

  // 4. COMPLETED / STOPPED — PPE Violations detected
  if (nonCompliant > 0 || recordedIncidents.length > 0) {
    const countViolations = recordedIncidents.length || nonCompliant;
    const headline =
      source === "image"
        ? t(
            `Non-conformité EPI détectée — ${nonCompliant} personne(s) sur ${totalPeople} en infraction (${missingSummary})`,
            `PPE non-compliance detected — ${nonCompliant} of ${totalPeople} person(s) non-compliant (${missingSummary})`,
          )
        : t(
            `Analyse terminée — ${countViolations} incident(s) EPI confirmé(s) (${missingSummary})`,
            `Analysis complete — ${countViolations} confirmed PPE incident(s) (${missingSummary})`,
          );
    const detail =
      source === "image"
        ? t(
            `${countViolations} incident(s) ponctuel(s) enregistré(s) dans le tableau de bord · ${compliant} conforme(s), ${unknown} indéterminé(s).`,
            `${countViolations} point-in-time incident(s) recorded to the dashboard · ${compliant} compliant, ${unknown} indeterminate.`,
          )
        : t(
            `${result?.frames ?? 0} frames analysées en ${formatDuration(result?.elapsed_seconds)} · Tous les incidents horodatés sont disponibles ci-dessous et dans le tableau de bord.`,
            `${result?.frames ?? 0} frames analyzed in ${formatDuration(result?.elapsed_seconds)} · All timestamped incidents are listed below and on the dashboard.`,
          );
    return {
      tone: "danger",
      badge: t("Non conforme", "Non-compliant"),
      headline,
      detail,
      recommendations,
      speechText: `${headline}. ${recommendations[0] ?? ""}`,
      copyText: `[SafeWork AI] ${headline}\n${detail}\n${recommendations.map((r) => `- ${r}`).join("\n")}`,
    };
  }

  // 5. COMPLETED / STOPPED — All detected workers are fully compliant!
  const obsCompliant = result?.observations?.COMPLIANT ?? compliant;
  const obsUnknown = result?.observations?.UNKNOWN ?? unknown;
  if (compliant > 0 || (source !== "image" && obsCompliant > 0 && recordedIncidents.length === 0)) {
    const headline =
      source === "image"
        ? t(
            unknown > 0
              ? `Aucune violation détectée — ${compliant} personne(s) conforme(s) et ${unknown} partiellement visible(s)`
              : `Situation conforme — ${compliant} personne(s) sur ${totalPeople} portent tous les EPI requis`,
            unknown > 0
              ? `No violation detected — ${compliant} compliant and ${unknown} partially visible`
              : `All clear — all ${compliant} of ${totalPeople} person(s) are wearing required PPE`,
          )
        : t(
            "Analyse terminée — Aucune violation EPI confirmée sur la séquence",
            "Analysis complete — No confirmed PPE violations across the sequence",
          );
    const detail = t(
      `Contrôle local terminé sur ${(result?.device ?? "auto").toUpperCase()}${result?.latency_ms ? ` (${Math.round(result.latency_ms)} ms/frame)` : ""}. Aucun incident ouvert.`,
      `Local check finished on ${(result?.device ?? "auto").toUpperCase()}${result?.latency_ms ? ` (${Math.round(result.latency_ms)} ms/frame)` : ""}. Zero open incidents.`,
    );
    return {
      tone: "good",
      badge: t("Conforme", "Compliant"),
      headline,
      detail,
      recommendations,
      speechText: headline,
      copyText: `[SafeWork AI] ${headline}\n${detail}`,
    };
  }

  // 6. COMPLETED / STOPPED — Indeterminate only (people visible, some PPE not visible)
  if (totalPeople > 0 || obsUnknown > 0) {
    const headline = t(
      `Contrôle partiel (indéterminé) — ${totalPeople || "Des"} personne(s) détectée(s), certains EPI sont hors champ ou peu visibles`,
      `Partial check (indeterminate) — ${totalPeople || "Workers"} detected, some PPE is out of frame or occluded`,
    );
    const detail = t(
      "Par sécurité méthodologique, un EPI non visible n’est pas compté comme une violation. Aucun incident n’a été généré.",
      "By design, an unobserved PPE item is never flagged as a violation. No incident was created.",
    );
    return {
      tone: "warn",
      badge: t("Indéterminé", "Indeterminate"),
      headline,
      detail,
      recommendations,
      speechText: `${headline}. ${recommendations[0] ?? ""}`,
      copyText: `[SafeWork AI] ${headline}\n${detail}`,
    };
  }

  // 7. No person detected
  const headline = t(
    "Aucun travailleur détecté dans le média analysé",
    "No workers detected in the analyzed media",
  );
  const detail = t(
    "Aucune personne n’a dépassé le seuil de confiance configuré. Essayez d’abaisser légèrement le seuil ou d’augmenter la résolution d’inférence (800–960 px).",
    "No person exceeded the configured confidence threshold. Try lowering the threshold slightly or raising inference size (800–960 px).",
  );
  return {
    tone: "neutral",
    badge: t("Aucune personne", "No workers"),
    headline,
    detail,
    recommendations: [],
    speechText: headline,
    copyText: `[SafeWork AI] ${headline}\n${detail}`,
  };
}

export function AnalysisBriefing({
  source,
  status,
  result,
  incidents,
  language,
  t,
}: {
  source: string;
  status?: string;
  result?: Result | null;
  incidents?: Incident[];
  language: string;
  t: Translate;
}) {
  const [copied, setCopied] = useState(false);

  if (!status && !result) return null;

  const summary = buildAnalysisSummary({
    source,
    status,
    result,
    incidents,
    t,
  });

  const Icon =
    summary.tone === "danger"
      ? ShieldAlert
      : summary.tone === "warn"
        ? AlertTriangle
        : summary.tone === "good"
          ? CheckCircle2
          : summary.tone === "info"
            ? Loader2
            : HelpCircle;

  async function onCopy() {
    try {
      await navigator.clipboard.writeText(summary.copyText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable
    }
  }

  return (
    <section
      className={`panel briefing briefing-${summary.tone}`}
      role={summary.tone === "danger" ? "alert" : "status"}
      aria-live="polite"
    >
      <div className="briefing-head">
        <div className="briefing-title">
          <Icon
            size={22}
            className={summary.tone === "info" ? "spin" : undefined}
          />
          <div>
            <div className="toolbar">
              <span className={`badge ${summary.tone === "danger" ? "bad" : summary.tone === "good" ? "good" : summary.tone === "warn" ? "warn" : "neutral"}`}>
                {summary.badge}
              </span>
              <strong>{summary.headline}</strong>
            </div>
            <p className="briefing-detail">{summary.detail}</p>
          </div>
        </div>
        <div className="toolbar">
          <button
            type="button"
            className="secondary"
            onClick={() => speakText(summary.speechText, language, true)}
            title={t("Lire le bilan à voix haute", "Speak summary aloud")}
          >
            <Volume2 size={14} /> {t("Écouter", "Speak")}
          </button>
          <button
            type="button"
            className="secondary"
            onClick={() => void onCopy()}
            title={t("Copier le bilan HSE", "Copy HSE summary")}
          >
            {copied ? <Check size={14} /> : <Copy size={14} />}{" "}
            {copied ? t("Copié", "Copied") : t("Copier", "Copy")}
          </button>
        </div>
      </div>

      {summary.recommendations.length > 0 && (
        <ul className="briefing-actions">
          {summary.recommendations.map((rec, idx) => (
            <li key={idx}>{rec}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
