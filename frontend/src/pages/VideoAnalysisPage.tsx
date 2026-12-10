import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UploadCloud } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  api,
  equipmentLabel,
  formatDuration,
  request,
} from "../api";
import { AnalysisBriefing } from "../components/AnalysisBriefing";
import {
  Message,
  PeopleList,
  PpeColorLegend,
  StatusBadge,
} from "../components/Common";
import type { Session, ToastMessage, Translate } from "../types";

export function VideoAnalysisPage({
  t,
  language,
  pushToast,
}: {
  t: Translate;
  language: string;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}) {
  const [file, choose] = useState<File>();
  const [url, setUrl] = useState<string>();
  const [id, setId] = useState("");
  const [threshold, setThreshold] = useState(0.5);
  const [imgsz, setImgsz] = useState<320 | 480 | 640 | 800 | 960>(640);
  const [frameSkip, setFrameSkip] = useState(1);
  const resultVideoRef = useRef<HTMLVideoElement | null>(null);
  const cache = useQueryClient();

  const status = useQuery({
    queryKey: ["session", id],
    enabled: Boolean(id),
    queryFn: () => request<Session>("/sessions/" + id),
    refetchInterval: (q) =>
      !q.state.data || q.state.data.status === "RUNNING" ? 900 : false,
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

  useEffect(() => {
    if (!active || !id) return;
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = protocol + "//" + location.host + api + "/ws/" + id;
    let socket: WebSocket | undefined;
    let closed = false;
    socket = new WebSocket(wsUrl);
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (
        message.type === "ANALYSIS_PROGRESS" ||
        message.type === "DETECTION_RESULT"
      ) {
        cache.setQueryData<Session>(["session", id], (old) =>
          old ? { ...old, progress: message.data } : old,
        );
      } else if (
        message.type === "ANALYSIS_COMPLETED" ||
        message.type === "SESSION_STOPPED"
      ) {
        closed = true;
        void cache.invalidateQueries({ queryKey: ["session", id] });
        void cache.invalidateQueries({ queryKey: ["overview"] });
        void cache.invalidateQueries({ queryKey: ["notifications"] });
        pushToast({
          severity: "INFO",
          title: t("Analyse vidéo terminée", "Video analysis completed"),
          detail: file?.name,
        });
      }
    };
    socket.onclose = () => {
      if (!closed) {
        void cache.invalidateQueries({ queryKey: ["session", id] });
      }
    };
    return () => {
      closed = true;
      socket?.close();
    };
  }, [active, cache, file?.name, id, pushToast, t]);

  const start = useMutation({
    mutationFn: () => {
      if (!file) {
        throw new Error(t("Sélectionnez une vidéo.", "Select a video."));
      }
      const body = new FormData();
      body.set("file", file);
      body.set("threshold", String(threshold));
      body.set("imgsz", String(imgsz));
      body.set("frame_skip", String(frameSkip));
      body.set("language", language === "en" ? "en" : "fr");
      return request<{ id: string }>("/analysis/videos", {
        method: "POST",
        body,
      });
    },
    onSuccess: (value) => setId(value.id),
  });

  const cancel = useMutation({
    mutationFn: () =>
      request("/analysis/videos/" + id + "/cancel", { method: "POST" }),
  });

  const output = status.data?.progress ?? status.data?.result;
  const done = status.data?.status === "COMPLETED";
  const resultUrl = `${api}/analysis/videos/${id}/result`;
  const issue =
    start.error?.message ||
    cancel.error?.message ||
    status.error?.message ||
    output?.error;

  const progressPct =
    output?.progress_ratio != null ? Math.round(output.progress_ratio * 100) : null;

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
              "Sélectionnez ou déposez une vidéo (MP4, MOV, AVI, MKV)",
              "Select or drop a video (MP4, MOV, AVI, MKV)",
            )}
          <input
            type="file"
            onChange={(event) => choose(event.target.files?.[0])}
            disabled={active}
            accept=".mp4,.mov,.avi,.mkv"
          />
        </label>

        <button
          disabled={start.isPending || active || !file}
          onClick={() => start.mutate()}
        >
          {t("Lancer l’analyse", "Start analysis")}
        </button>

        {active && (
          <button
            className="secondary"
            disabled={cancel.isPending}
            onClick={() => cancel.mutate()}
          >
            {t("Annuler", "Cancel")}
          </button>
        )}
      </section>

      <details className="panel">
        <summary>{t("Paramètres d’inférence", "Inference parameters")}</summary>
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
          <label>
            {t("Saut de frames", "Frame skip")}
            <input
              type="number"
              min="1"
              max="10"
              value={frameSkip}
              disabled={active}
              onChange={(e) => setFrameSkip(Number(e.target.value))}
            />
          </label>
        </div>
      </details>

      {issue && <Message error>{issue}</Message>}

      {status.data && (
        <AnalysisBriefing
          source="video"
          status={status.data.status}
          result={output}
          incidents={status.data.incidents}
          language={language}
          t={t}
        />
      )}

      {status.data && (
        <section className="panel">
          <div className="panel-head">
            <div className="toolbar">
              <StatusBadge status={status.data.status} t={t} />
              <span>
                {output?.frames ?? 0}
                {output?.total_frames ? ` / ${output.total_frames}` : ""}{" "}
                frames
              </span>
              {output?.fps ? <span>· {output.fps.toFixed(1)} FPS</span> : null}
              {output?.elapsed_seconds != null && (
                <span>
                  · {t("Écoulé", "Elapsed")}:{" "}
                  {formatDuration(output.elapsed_seconds)}
                </span>
              )}
              {active && output?.eta_seconds != null && (
                <span>
                  · {t("Restant estimé", "Estimated remaining")}:{" "}
                  {formatDuration(output.eta_seconds)}
                </span>
              )}
            </div>
            {progressPct != null && <strong>{progressPct}%</strong>}
          </div>
          {output?.total_frames ? (
            <progress
              max={output.total_frames}
              value={output.frames ?? 0}
              aria-label={t("Progression vidéo", "Video progress")}
            />
          ) : null}
        </section>
      )}

      <div className="columns">
        <section className="panel media">
          <h2>{t("Vidéo originale", "Original video")}</h2>
          {url ? (
            <video controls src={url} />
          ) : (
            <div className="empty">
              {t("Aucune vidéo sélectionnée", "No video selected")}
            </div>
          )}
        </section>

        <section className="panel media">
          <h2>{t("Vidéo annotée (H.264)", "Annotated video (H.264)")}</h2>
          {done ? (
            <video ref={resultVideoRef} controls src={resultUrl} />
          ) : (
            <div className="empty">
              {active
                ? t("Traitement en cours…", "Processing in progress…")
                : t("En attente de résultats", "Waiting for results")}
            </div>
          )}
        </section>
      </div>

      {done && (
        <>
          <section className="panel">
            <PpeColorLegend counts={output?.equipment_counts} t={t} />
          </section>

          <section className="panel">
            <h2>
              {t("Incidents horodatés dans la vidéo", "Timestamped video incidents")}
            </h2>
            {!status.data?.incidents?.length ? (
              <div className="empty">
                {t("Aucune violation confirmée", "No confirmed violations")}
              </div>
            ) : (
              status.data.incidents.map((item) => {
                const sec = item.evidence?.timestamp ?? 0;
                return (
                  <div className="row" key={item.id}>
                    <div>
                      <strong>{equipmentLabel(item.equipment, t)}</strong>
                      <small className="block">
                        t = {sec.toFixed(2)} s ·{" "}
                        {t("Suivi", "Track")} #{item.evidence?.track_id ?? "—"} ·{" "}
                        {item.evidence?.confidence != null
                          ? `${Math.round(item.evidence.confidence * 100)}%`
                          : "—"}
                      </small>
                    </div>
                    <div className="toolbar">
                      <StatusBadge status={item.status} t={t} />
                      <button
                        className="secondary"
                        onClick={() => {
                          if (resultVideoRef.current) {
                            resultVideoRef.current.currentTime = Math.max(
                              0,
                              sec - 0.5,
                            );
                            void resultVideoRef.current.play().catch(() => {});
                          }
                        }}
                      >
                        {t("Aller à", "Seek to")} {sec.toFixed(1)}s
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </section>

          <section className="panel">
            <h2>{t("Dernière frame & Exports", "Last frame & Exports")}</h2>
            <PeopleList people={output?.people} t={t} />
            <div className="toolbar top-gap">
              <a
                className="button"
                href={resultUrl}
                download={`safework-${id.slice(0, 8)}.mp4`}
              >
                {t("Télécharger la vidéo annotée", "Download annotated video")}
              </a>
              {["pdf", "json", "csv"].map((format) => (
                <a
                  className="button secondary"
                  key={format}
                  href={`${api}/reports/sessions/${id}?format=${format}&lang=${language}`}
                  download={`safework-${id.slice(0, 8)}.${format}`}
                >
                  {t("Rapport", "Report")} {format.toUpperCase()}
                </a>
              ))}
            </div>
          </section>
        </>
      )}
    </>
  );
}
