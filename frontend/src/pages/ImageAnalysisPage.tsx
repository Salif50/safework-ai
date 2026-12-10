import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Maximize2, UploadCloud, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, equipmentLabel, request } from "../api";
import {
  BeforeAfterSlider,
  Message,
  PeopleList,
  StatusBadge,
} from "../components/Common";
import type { AnnotationOptions, Session, Translate } from "../types";

export function ImageAnalysisPage({ t }: { t: Translate }) {
  const [file, choose] = useState<File>();
  const [url, setUrl] = useState<string>();
  const [id, setId] = useState("");
  const [threshold, setThreshold] = useState(0.5);
  const [imgsz, setImgsz] = useState<320 | 480 | 640 | 800 | 960>(640);
  const [viewMode, setViewMode] = useState<"side" | "slider">("side");
  const [zoomSrc, setZoomSrc] = useState<string | null>(null);
  const cache = useQueryClient();
  const [annotation, setAnnotation] = useState<AnnotationOptions>({
    boxes: true,
    scores: true,
    classes: true,
    tracking: false,
    equipment: true,
    compliance: true,
  });

  const status = useQuery({
    queryKey: ["session", id],
    enabled: Boolean(id),
    queryFn: () => request<Session>("/sessions/" + id),
    refetchInterval: (q) =>
      !q.state.data || q.state.data.status === "RUNNING" ? 600 : false,
  });

  const active = status.data?.status === "RUNNING";

  useEffect(() => {
    if (!file) {
      setUrl(undefined);
      return;
    }
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);

  const start = useMutation({
    mutationFn: () => {
      if (!file) {
        throw new Error(t("Sélectionnez une image.", "Select an image."));
      }
      const body = new FormData();
      body.set("file", file);
      body.set("threshold", String(threshold));
      body.set("imgsz", String(imgsz));
      body.set("annotation", JSON.stringify(annotation));
      return request<{ id: string }>("/analysis/images", {
        method: "POST",
        body,
      });
    },
    onSuccess: (value) => setId(value.id),
  });

  const output = status.data?.result;
  const done = status.data?.status === "COMPLETED";
  const imageIncidents = status.data?.incidents ?? [];

  useEffect(() => {
    if (!done) return;
    void cache.invalidateQueries({ queryKey: ["overview"] });
    void cache.invalidateQueries({ queryKey: ["incident-stats"] });
    void cache.invalidateQueries({ queryKey: ["incidents"] });
    void cache.invalidateQueries({ queryKey: ["notifications"] });
    void cache.invalidateQueries({ queryKey: ["analytics-sessions"] });
  }, [cache, done, id]);

  const resultUrl = `${api}/analysis/images/${id}/result`;
  const issue =
    start.error?.message || status.error?.message || output?.error;

  const peopleCount = output?.people?.length ?? 0;
  const equipmentTotal = Object.values(output?.equipment_counts ?? {}).reduce(
    (sum, v) => sum + v,
    0,
  );

  return (
    <>
      <section className="panel toolbar">
        <label
          className="drop"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            if (!active) choose(event.dataTransfer.files[0]);
          }}
        >
          <UploadCloud size={22} />
          {file?.name ??
            t(
              "Sélectionnez ou déposez une image (JPG, PNG, WEBP)",
              "Select or drop an image (JPG, PNG, WEBP)",
            )}
          <input
            type="file"
            onChange={(event) => choose(event.target.files?.[0])}
            disabled={active}
            accept=".jpg,.jpeg,.png,.webp"
          />
        </label>

        <button
          disabled={start.isPending || active || !file}
          onClick={() => start.mutate()}
        >
          {t("Analyser l’image", "Analyze image")}
        </button>

        {done && url && (
          <div className="toolbar">
            <button
              className={viewMode === "side" ? "" : "secondary"}
              onClick={() => setViewMode("side")}
            >
              {t("Côte à côte", "Side by side")}
            </button>
            <button
              className={viewMode === "slider" ? "" : "secondary"}
              onClick={() => setViewMode("slider")}
            >
              {t("Comparateur", "Before / After")}
            </button>
          </div>
        )}
      </section>

      <details className="panel">
        <summary>
          {t("Paramètres d’inférence et d’affichage", "Inference & display options")}
        </summary>
        <div className="controls-grid">
          <label>
            {t("Seuil de confiance", "Confidence threshold")}
            <input
              type="number"
              min="0.15"
              max="1"
              step="0.05"
              value={threshold}
              disabled={active}
              onChange={(e) => setThreshold(Number(e.target.value))}
            />
          </label>
          <label>
            {t("Résolution (px)", "Inference size (px)")}
            <select
              value={imgsz}
              disabled={active}
              onChange={(e) =>
                setImgsz(Number(e.target.value) as 320 | 480 | 640 | 800 | 960)
              }
            >
              {[320, 480, 640, 800, 960].map((v) => (
                <option key={v} value={v}>
                  {v}px
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="toolbar top-gap">
          {Object.entries({
            boxes: t("Cadres", "Boxes"),
            scores: t("Confiance", "Confidence"),
            classes: t("Classes", "Classes"),
            equipment: t("Équipements", "Equipment"),
            compliance: t("Conformité", "Compliance"),
          }).map(([key, label]) => {
            const option = key as keyof AnnotationOptions;
            return (
              <label className="check" key={option}>
                <input
                  type="checkbox"
                  checked={annotation[option]}
                  disabled={active}
                  onChange={(event) =>
                    setAnnotation({
                      ...annotation,
                      [option]: event.target.checked,
                    })
                  }
                />
                {label}
              </label>
            );
          })}
        </div>
      </details>

      {issue && <Message error>{issue}</Message>}

      {done && viewMode === "slider" && url ? (
        <section className="panel">
          <div className="panel-head">
            <h2>{t("Comparaison avant / après", "Before / After comparison")}</h2>
            <button
              className="secondary"
              onClick={() => setZoomSrc(resultUrl)}
            >
              <Maximize2 size={15} /> {t("Zoom", "Zoom")}
            </button>
          </div>
          <BeforeAfterSlider beforeSrc={url} afterSrc={resultUrl} t={t} />
        </section>
      ) : (
        <div className="columns">
          <section className="panel media">
            <div className="panel-head">
              <h2>Original</h2>
              {url && (
                <button className="secondary" onClick={() => setZoomSrc(url)}>
                  <Maximize2 size={15} />
                </button>
              )}
            </div>
            {url ? (
              <img src={url} alt="Original" />
            ) : (
              <div className="empty">
                {t("Aucune image sélectionnée", "No image selected")}
              </div>
            )}
          </section>

          <section className="panel media">
            <div className="panel-head">
              <h2>{t("Résultat annoté", "Annotated result")}</h2>
              {done && (
                <button
                  className="secondary"
                  onClick={() => setZoomSrc(resultUrl)}
                >
                  <Maximize2 size={15} />
                </button>
              )}
            </div>
            {done ? (
              <img
                src={resultUrl}
                alt={t("Analyse annotée", "Annotated analysis")}
              />
            ) : (
              <div className="empty">
                {active
                  ? t("Inférence en cours…", "Running inference…")
                  : t("En attente de résultats", "Waiting for results")}
              </div>
            )}
          </section>
        </div>
      )}

      {done && (
        <>
          <div className="metrics compact-metrics">
            <article className="panel metric">
              <span>{t("Personnes détectées", "People detected")}</span>
              <strong>{peopleCount}</strong>
            </article>
            <article className="panel metric">
              <span>{t("Équipements détectés", "Equipment detected")}</span>
              <strong>{equipmentTotal}</strong>
            </article>
            <article className="panel metric">
              <span>{t("Incidents enregistrés", "Recorded incidents")}</span>
              <strong className={imageIncidents.length > 0 ? "bad-text" : undefined}>
                {imageIncidents.length}
              </strong>
            </article>
            <article className="panel metric">
              <span>{t("Latence", "Latency")}</span>
              <strong>
                {output?.latency_ms != null
                  ? `${Math.round(output.latency_ms)} ms`
                  : "—"}
              </strong>
            </article>
            <article className="panel metric">
              <span>{t("Périphérique", "Device")}</span>
              <strong>{(output?.device ?? "—").toUpperCase()}</strong>
            </article>
          </div>

          {imageIncidents.length > 0 && (
            <section className="panel">
              <h2>
                {t(
                  "Incidents ponctuels enregistrés",
                  "Recorded point-in-time incidents",
                )}
              </h2>
              {imageIncidents.map((item) => (
                <div className="row" key={item.id}>
                  <div>
                    <strong>{equipmentLabel(item.equipment, t)}</strong>
                    <small className="block">
                      {item.evidence?.person_index != null
                        ? `${t("Personne", "Person")} #${item.evidence.person_index} · `
                        : ""}
                      {item.evidence?.confidence != null
                        ? `${Math.round(item.evidence.confidence * 100)}% · `
                        : ""}
                      {t("Observation ponctuelle", "Point-in-time observation")}
                    </small>
                  </div>
                  <div className="toolbar">
                    {item.evidence?.severity && (
                      <StatusBadge status={item.evidence.severity} />
                    )}
                    <StatusBadge status={item.status} />
                  </div>
                </div>
              ))}
            </section>
          )}

          <section className="panel">
            <h2>{t("Conformité par personne", "Compliance per person")}</h2>
            <p className="muted note">
              {t(
                "Observation ponctuelle sur image statique (sans suivi temporel). Les absences explicitement détectées (ABSENT) sont enregistrées comme incidents ponctuels ; un équipement non détecté reste marqué NOT_VISIBLE / indéterminé.",
                "Point-in-time observation on a static image (no temporal tracking). Explicitly detected absences (ABSENT) are recorded as point-in-time incidents; undetected equipment remains marked NOT_VISIBLE / indeterminate.",
              )}
            </p>
            <PeopleList people={output?.people} t={t} />
            {Object.keys(output?.equipment_counts ?? {}).length > 0 && (
              <div className="equip-tags top-gap">
                {Object.entries(output?.equipment_counts ?? {}).map(
                  ([key, count]) => (
                    <span className="equip-tag present" key={key}>
                      {equipmentLabel(key, t)}: {count}
                    </span>
                  ),
                )}
              </div>
            )}
            <div className="toolbar top-gap">
              <a
                className="button"
                href={resultUrl}
                download={`safework-${id.slice(0, 8)}.jpg`}
              >
                {t("Télécharger l’image annotée", "Download annotated image")}
              </a>
              {["pdf", "json", "csv"].map((format) => (
                <a
                  className="button secondary"
                  key={format}
                  href={`${api}/reports/sessions/${id}?format=${format}`}
                  download={`safework-${id.slice(0, 8)}.${format}`}
                >
                  {format.toUpperCase()}
                </a>
              ))}
            </div>
          </section>
        </>
      )}

      {zoomSrc && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          onClick={() => setZoomSrc(null)}
        >
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <button
              className="secondary modal-close"
              onClick={() => setZoomSrc(null)}
              aria-label={t("Fermer", "Close")}
            >
              <X size={18} />
            </button>
            <img src={zoomSrc} alt={t("Vue agrandie", "Zoomed view")} />
          </div>
        </div>
      )}
    </>
  );
}
