import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Layers, Maximize2, UploadCloud, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api, equipmentLabel, request } from "../api";
import { AnalysisBriefing } from "../components/AnalysisBriefing";
import {
  BeforeAfterSlider,
  Message,
  PeopleList,
  PpeColorLegend,
  StatusBadge,
} from "../components/Common";
import type {
  AnnotationOptions,
  BatchImageResponse,
  Session,
  Translate,
} from "../types";

export function ImageAnalysisPage({
  t,
  language,
}: {
  t: Translate;
  language: string;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [url, setUrl] = useState<string>();
  const [id, setId] = useState("");
  const [batchIds, setBatchIds] = useState<{ id: string; name: string }[]>([]);
  const [threshold, setThreshold] = useState(0.45);
  const [imgsz, setImgsz] = useState<320 | 480 | 640 | 800 | 960>(800);
  const [highPrecision, setHighPrecision] = useState(true);
  const [blurFaces, setBlurFaces] = useState(false);
  const [viewMode, setViewMode] = useState<"side" | "slider">("side");
  const [zoomSrc, setZoomSrc] = useState<string | null>(null);
  const [annotation, setAnnotation] = useState<AnnotationOptions>({
    boxes: true,
    scores: true,
    classes: true,
    tracking: false,
    equipment: true,
    compliance: true,
    blur_faces: false,
  });
  const cache = useQueryClient();

  const primaryFile = files.length === 1 ? files[0] : undefined;

  const status = useQuery({
    queryKey: ["session", id],
    enabled: Boolean(id),
    queryFn: () => request<Session>("/sessions/" + id),
    refetchInterval: (q) =>
      !q.state.data || q.state.data.status === "RUNNING" ? 600 : false,
  });

  const batchStatus = useQuery({
    queryKey: ["image-batch", batchIds.map((b) => b.id).join(",")],
    enabled: batchIds.length > 0,
    queryFn: () =>
      Promise.all(
        batchIds.map((entry) => request<Session>("/sessions/" + entry.id)),
      ),
    refetchInterval: (q) => {
      const list = q.state.data;
      if (!list) return 700;
      return list.some((s) => s.status === "RUNNING") ? 700 : false;
    },
  });

  const batchRunning =
    batchStatus.data?.some((s) => s.status === "RUNNING") ?? false;
  const active = status.data?.status === "RUNNING" || batchRunning;

  useEffect(() => {
    if (!primaryFile) {
      setUrl(undefined);
      return;
    }
    const next = URL.createObjectURL(primaryFile);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [primaryFile]);

  const start = useMutation({
    mutationFn: async () => {
      if (files.length === 0) {
        throw new Error(
          t("Sélectionnez au moins une image.", "Select at least one image."),
        );
      }
      const annPayload = { ...annotation, blur_faces: blurFaces };
      const activeLang = language === "en" ? "en" : "fr";
      if (files.length === 1) {
        const body = new FormData();
        body.set("file", files[0]);
        body.set("threshold", String(threshold));
        body.set("imgsz", String(imgsz));
        body.set("blur_faces", String(blurFaces));
        body.set("augment", String(highPrecision));
        body.set("language", activeLang);
        body.set("annotation", JSON.stringify(annPayload));
        const res = await request<{ id: string }>("/analysis/images", {
          method: "POST",
          body,
        });
        return { mode: "single" as const, id: res.id };
      }
      const body = new FormData();
      for (const f of files.slice(0, 20)) {
        body.append("files", f);
      }
      body.set("threshold", String(threshold));
      body.set("imgsz", String(imgsz));
      body.set("blur_faces", String(blurFaces));
      body.set("augment", String(highPrecision));
      body.set("language", activeLang);
      body.set("annotation", JSON.stringify(annPayload));
      const res = await request<BatchImageResponse>("/analysis/images/batch", {
        method: "POST",
        body,
      });
      return { mode: "batch" as const, sessions: res.sessions };
    },
    onSuccess: (value) => {
      if (value.mode === "single") {
        setBatchIds([]);
        setId(value.id);
      } else {
        setBatchIds(
          value.sessions.map((s) => ({ id: s.id, name: s.name })),
        );
        setId(value.sessions[0]?.id ?? "");
      }
    },
  });

  const output = status.data?.result;
  const done = status.data?.status === "COMPLETED";
  const imageIncidents = status.data?.incidents ?? [];

  useEffect(() => {
    if (!done && !(batchIds.length > 0 && !batchRunning && batchStatus.data)) {
      return;
    }
    void cache.invalidateQueries({ queryKey: ["overview"] });
    void cache.invalidateQueries({ queryKey: ["incident-stats"] });
    void cache.invalidateQueries({ queryKey: ["incidents"] });
    void cache.invalidateQueries({ queryKey: ["notifications"] });
    void cache.invalidateQueries({ queryKey: ["analytics-sessions"] });
    void cache.invalidateQueries({ queryKey: ["sessions-history"] });
  }, [batchIds.length, batchRunning, batchStatus.data, cache, done, id]);

  const resultUrl = `${api}/analysis/images/${id}/result`;
  const issue =
    start.error?.message || status.error?.message || output?.error;

  const peopleCount = output?.people?.length ?? 0;
  const equipmentTotal = Object.values(output?.equipment_counts ?? {}).reduce(
    (sum, v) => sum + v,
    0,
  );

  function selectFiles(list: FileList | null) {
    if (!list || list.length === 0) return;
    setFiles(Array.from(list).slice(0, 20));
  }

  return (
    <>
      <section className="panel toolbar">
        <label
          className="drop"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            if (!active) selectFiles(event.dataTransfer.files);
          }}
        >
          <UploadCloud size={22} />
          {files.length === 1
            ? files[0].name
            : files.length > 1
              ? `${files.length} ${t("images sélectionnées (lot)", "images selected (batch)")}`
              : t(
                  "Sélectionnez ou déposez 1 à 20 images (JPG, PNG, WEBP)",
                  "Select or drop 1 to 20 images (JPG, PNG, WEBP)",
                )}
          <input
            type="file"
            multiple
            onChange={(event) => selectFiles(event.target.files)}
            disabled={active}
            accept=".jpg,.jpeg,.png,.webp"
          />
        </label>

        <button
          disabled={start.isPending || active || files.length === 0}
          onClick={() => start.mutate()}
        >
          {files.length > 1 ? (
            <>
              <Layers size={15} />{" "}
              {t(`Analyser le lot (${files.length})`, `Analyze batch (${files.length})`)}
            </>
          ) : (
            t("Analyser l’image", "Analyze image")
          )}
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
          {t("Paramètres d’inférence, RGPD et affichage", "Inference, GDPR & display options")}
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
          <label className="check">
            <input
              type="checkbox"
              checked={highPrecision}
              disabled={active}
              onChange={(e) => setHighPrecision(e.target.checked)}
            />
            {t(
              "Haute précision multi-échelle (Casque, Gilet, Gants, Chaussures, Lunettes)",
              "High-precision multi-scale TTA (Helmet, Vest, Gloves, Boots, Goggles)",
            )}
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={blurFaces}
              disabled={active}
              onChange={(e) => setBlurFaces(e.target.checked)}
            />
            {t("Flouter les visages (RGPD)", "Blur faces (GDPR)")}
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
                  checked={Boolean(annotation[option])}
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

      {(active || done || status.data?.status === "FAILED") && (
        <AnalysisBriefing
          source="image"
          status={status.data?.status ?? (active ? "RUNNING" : undefined)}
          result={output}
          incidents={imageIncidents}
          language={language}
          t={t}
        />
      )}

      {batchStatus.data && batchStatus.data.length > 0 && (
        <section className="panel">
          <div className="panel-head">
            <h2>
              {t("Résultats du lot", "Batch results")} (
              {batchStatus.data.filter((s) => s.status === "COMPLETED").length}/
              {batchStatus.data.length})
            </h2>
          </div>
          {batchStatus.data.map((item) => {
            const incCount = item.incidents?.length ?? 0;
            return (
              <div className="row" key={item.id}>
                <div>
                  <strong>{item.name}</strong>
                  <small className="block">
                    {t("Personnes", "People")}: {item.result?.people?.length ?? 0}{" "}
                    · {t("Incidents", "Incidents")}:{" "}
                    <b className={incCount > 0 ? "bad-text" : undefined}>
                      {incCount}
                    </b>
                  </small>
                </div>
                <div className="toolbar">
                  <StatusBadge status={item.status} t={t} />
                  <button
                    type="button"
                    className={id === item.id ? "" : "secondary"}
                    onClick={() => setId(item.id)}
                  >
                    {t("Afficher", "Inspect")}
                  </button>
                </div>
              </div>
            );
          })}
        </section>
      )}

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
                {files.length > 1
                  ? t(
                      "Mode lot actif : sélectionnez une image ci-dessus pour voir son résultat annoté",
                      "Batch mode active: select an image above to view its annotated result",
                    )
                  : t("Aucune image sélectionnée", "No image selected")}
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
          <section className="panel">
            <PpeColorLegend counts={output?.equipment_counts} t={t} />
          </section>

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
              <strong
                className={imageIncidents.length > 0 ? "bad-text" : undefined}
              >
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
                      <StatusBadge status={item.evidence.severity} t={t} />
                    )}
                    <StatusBadge status={item.status} t={t} />
                  </div>
                </div>
              ))}
            </section>
          )}

          <section className="panel">
            <h2>{t("Conformité par personne", "Compliance per person")}</h2>
            <p className="muted note">
              {t(
                "Observation ponctuelle sur image statique (sans suivi temporel). Les absences explicitement détectées (ABSENT) et alertes spatiales sont enregistrées comme incidents ponctuels ; un équipement non détecté reste marqué NOT_VISIBLE / indéterminé.",
                "Point-in-time observation on a static image (no temporal tracking). Explicitly detected absences (ABSENT) and spatial hazards are recorded as point-in-time incidents; undetected equipment remains marked NOT_VISIBLE / indeterminate.",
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
                  href={`${api}/reports/sessions/${id}?format=${format}&lang=${language}`}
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
