import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Aperture, Bell, Camera, Square, Video } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  api,
  enableAudio,
  equipmentLabel,
  json,
  playIncidentSound,
  request,
  speakText,
} from "../api";
import { AnalysisBriefing } from "../components/AnalysisBriefing";
import { Message, PeopleList, PpeColorLegend } from "../components/Common";
import type {
  AnnotationOptions,
  Session,
  ToastMessage,
  Translate,
} from "../types";

export function LiveDetectionPage({
  t,
  language,
  pushToast,
}: {
  t: Translate;
  language: string;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}) {
  const [id, setId] = useState("");
  const [sourceMode, setSourceMode] = useState<"webcam" | "rtsp">("webcam");
  const [camera, setCamera] = useState(0);
  const [rtspUrl, setRtspUrl] = useState("");
  const [streamName, setStreamName] = useState("");
  const [record, setRecord] = useState(false);
  const [threshold, setThreshold] = useState(0.5);
  const [imgsz, setImgsz] = useState<320 | 480 | 640 | 800 | 960>(640);
  const [frameSkip, setFrameSkip] = useState(1);
  const [blurFaces, setBlurFaces] = useState(false);
  const [forkliftAlerts, setForkliftAlerts] = useState(true);
  const [annotation, setAnnotation] = useState<AnnotationOptions>({
    boxes: true,
    scores: true,
    classes: true,
    tracking: true,
    equipment: true,
    compliance: true,
    blur_faces: false,
  });
  const [liveAlerts, setLiveAlerts] = useState<
    { id: string; equipment: string; at: string; resolved: boolean }[]
  >([]);
  const cache = useQueryClient();

  const cameras = useQuery({
    queryKey: ["cameras"],
    queryFn: () => request<{ index: number; name: string }[]>("/cameras"),
  });

  const status = useQuery({
    queryKey: ["session", id],
    enabled: Boolean(id),
    queryFn: () => request<Session>("/sessions/" + id),
    refetchInterval: (q) =>
      !q.state.data || q.state.data.status === "RUNNING" ? 1000 : false,
  });

  const active = status.data?.status === "RUNNING";
  const callbacksRef = useRef({ t, pushToast, language });
  callbacksRef.current = { t, pushToast, language };

  useEffect(() => {
    if (!active || !id) return;
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = protocol + "//" + location.host + api + "/ws/" + id;
    let socket: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    const seen = new Set<string>();

    function subscribe() {
      socket = new WebSocket(wsUrl);
      socket.onmessage = (event) => {
        const {
          t: tr,
          pushToast: notify,
          language: lang,
        } = callbacksRef.current;
        const message = JSON.parse(event.data);
        if (
          (message.type === "INCIDENT_CREATED" ||
            message.type === "INCIDENT_RESOLVED") &&
          message.data?.id
        ) {
          const key = `${message.type}:${message.data.id}`;
          if (!seen.has(key)) {
            seen.add(key);
            const resolved = message.type === "INCIDENT_RESOLVED";
            setLiveAlerts((prev) => [
              {
                id: key,
                equipment: message.data.equipment,
                at: new Date().toLocaleTimeString(),
                resolved,
              },
              ...prev.slice(0, 14),
            ]);
            if (!resolved) {
              playIncidentSound();
              const label = equipmentLabel(message.data.equipment, tr);
              const spoken =
                message.data.equipment === "forklift_proximity"
                  ? tr(
                      `Alerte critique ! Proximité dangereuse d’un chariot élévateur sur le travailleur numéro ${message.data.track_id}.`,
                      `Critical alert! Dangerous forklift proximity detected for worker number ${message.data.track_id}.`,
                    )
                  : message.data.equipment === "zone_intrusion"
                    ? tr(
                        `Alerte sécurité ! Intrusion en zone dangereuse détectée pour le travailleur numéro ${message.data.track_id}.`,
                        `Safety alert! Danger zone intrusion detected for worker number ${message.data.track_id}.`,
                      )
                    : tr(
                        `Alerte sécurité ! Absence de ${label} détectée sur le travailleur numéro ${message.data.track_id}.`,
                        `Safety alert! Missing ${label} detected on worker number ${message.data.track_id}.`,
                      );
              speakText(spoken, lang);
              notify({
                severity: "CRITICAL",
                title: tr("Violation confirmée", "Confirmed violation"),
                detail: `${label} · #${message.data.track_id}`,
              });
            } else {
              const label = equipmentLabel(message.data.equipment, tr);
              speakText(
                tr(
                  `Incident résolu : ${label} rétabli pour le travailleur numéro ${message.data.track_id}.`,
                  `Incident resolved: ${label} restored for worker number ${message.data.track_id}.`,
                ),
                lang,
              );
              notify({
                severity: "INFO",
                title: tr("Incident résolu", "Incident resolved"),
                detail: `${label} · #${message.data.track_id}`,
              });
            }
            void cache.invalidateQueries({ queryKey: ["overview"] });
            void cache.invalidateQueries({ queryKey: ["notifications"] });
          }
        } else if (message.type === "DETECTION_RESULT") {
          cache.setQueryData<Session>(["session", id], (old) =>
            old ? { ...old, progress: message.data } : old,
          );
        } else if (message.type === "SESSION_STOPPED" || message.type === "ERROR") {
          closed = true;
          void cache.invalidateQueries({ queryKey: ["session", id] });
          void cache.invalidateQueries({ queryKey: ["notifications"] });
        }
      };
      socket.onclose = () => {
        if (!closed) retry = setTimeout(subscribe, 1200);
      };
    }

    subscribe();
    return () => {
      closed = true;
      clearTimeout(retry);
      socket?.close();
    };
  }, [active, cache, id]);

  const start = useMutation({
    mutationFn: () => {
      if (sourceMode === "rtsp" && !rtspUrl.trim()) {
        throw new Error(
          t("Saisissez une URL RTSP/IP valide.", "Enter a valid RTSP/IP URL."),
        );
      }
      return request<{ id: string }>(
        "/live/sessions",
        json("POST", {
          camera,
          rtsp_url: sourceMode === "rtsp" ? rtspUrl.trim() : null,
          name: streamName.trim() || null,
          record,
          threshold,
          imgsz,
          frame_skip: frameSkip,
          blur_faces: blurFaces,
          forklift_alerts: forkliftAlerts,
          language: language === "en" ? "en" : "fr",
          annotation: { ...annotation, blur_faces: blurFaces },
        }),
      );
    },
    onSuccess: (value) => {
      setLiveAlerts([]);
      setId(value.id);
    },
  });

  const stop = useMutation({
    mutationFn: () =>
      request("/live/sessions/" + id + "/stop", { method: "POST" }),
  });

  const snapshot = useMutation({
    mutationFn: async () => {
      const response = await fetch(
        api + "/live/sessions/" + id + "/snapshot",
        { method: "POST" },
      );
      if (!response.ok) {
        throw new Error(t("Capture indisponible.", "Snapshot unavailable."));
      }
      const href = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = href;
      link.download = `safework-live-${id.slice(0, 8)}.jpg`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(href), 1000);
    },
  });

  const output = status.data?.progress ?? status.data?.result;
  const people = output?.people ?? [];
  const presentCount = people.length;
  const compliantCount = people.filter((p) => p.state === "COMPLIANT").length;
  const nonCompliantCount = people.filter(
    (p) => p.state === "NON_COMPLIANT",
  ).length;
  const unknownCount = people.filter(
    (p) => p.state === "UNKNOWN" || p.state === "PENDING",
  ).length;

  const issue =
    start.error?.message ||
    stop.error?.message ||
    snapshot.error?.message ||
    status.error?.message ||
    output?.error;

  return (
    <>
      <section className="panel toolbar">
        <label>
          {t("Type de flux", "Stream source")}
          <select
            value={sourceMode}
            disabled={active}
            onChange={(e) =>
              setSourceMode(e.target.value === "rtsp" ? "rtsp" : "webcam")
            }
          >
            <option value="webcam">{t("Webcam locale", "Local webcam")}</option>
            <option value="rtsp">{t("Caméra IP / RTSP", "IP / RTSP camera")}</option>
          </select>
        </label>

        {sourceMode === "webcam" ? (
          <label>
            {t("Caméra", "Camera")}
            {cameras.data?.length ? (
              <select
                value={camera}
                onChange={(event) => setCamera(Number(event.target.value))}
                disabled={active}
              >
                {cameras.data.map((device) => (
                  <option value={device.index} key={device.index}>
                    {device.name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="number"
                min="0"
                max="15"
                value={camera}
                onChange={(event) => setCamera(Number(event.target.value))}
                disabled={active}
              />
            )}
          </label>
        ) : (
          <>
            <label>
              {t("URL RTSP / HTTP", "RTSP / HTTP URL")}
              <input
                type="text"
                placeholder="rtsp://192.168.1.50:554/stream1"
                value={rtspUrl}
                disabled={active}
                onChange={(e) => setRtspUrl(e.target.value)}
              />
            </label>
            <label>
              {t("Nom du flux", "Stream label")}
              <input
                type="text"
                placeholder={t("Ex: Entrée Chantier Nord", "e.g. North Gate")}
                value={streamName}
                disabled={active}
                onChange={(e) => setStreamName(e.target.value)}
              />
            </label>
          </>
        )}

        <label className="check">
          <input
            type="checkbox"
            checked={record}
            disabled={active}
            onChange={(event) => setRecord(event.target.checked)}
          />
          <Video size={15} />
          {t("Enregistrer", "Record")}
        </label>

        <label className="check">
          <input
            type="checkbox"
            checked={blurFaces}
            disabled={active}
            onChange={(event) => setBlurFaces(event.target.checked)}
          />
          {t("Flouter visages (RGPD)", "Blur faces (GDPR)")}
        </label>

        <label className="check">
          <input
            type="checkbox"
            checked={forkliftAlerts}
            disabled={active}
            onChange={(event) => setForkliftAlerts(event.target.checked)}
          />
          {t("Alertes chariot", "Forklift alerts")}
        </label>

        <button
          disabled={start.isPending || active}
          onClick={() => {
            enableAudio();
            start.mutate();
          }}
        >
          <Camera size={16} /> {t("Démarrer", "Start")}
        </button>

        {active && (
          <>
            <button
              className="secondary"
              disabled={stop.isPending}
              onClick={() => stop.mutate()}
            >
              <Square size={15} /> {t("Arrêter", "Stop")}
            </button>
            <button
              className="secondary"
              disabled={snapshot.isPending}
              onClick={() => snapshot.mutate()}
            >
              {t("Capture", "Snapshot")}
            </button>
          </>
        )}
      </section>

      <details className="panel">
        <summary>
          {t(
            "Paramètres d’inférence et d’annotations",
            "Inference & annotation controls",
          )}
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
        <div className="toolbar top-gap">
          {Object.entries({
            boxes: t("Cadres", "Boxes"),
            scores: t("Confiance", "Confidence"),
            classes: t("Classes", "Classes"),
            tracking: t("Identifiants", "Track IDs"),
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

      {status.data && (
        <AnalysisBriefing
          source={sourceMode === "rtsp" ? "rtsp" : "live"}
          status={status.data.status}
          result={output}
          incidents={status.data.incidents}
          language={language}
          t={t}
        />
      )}

      <div className="metrics compact-metrics">
        <article className="panel metric">
          <span>{t("Travailleurs présents", "Workers present")}</span>
          <strong>{presentCount}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Conformes", "Compliant")}</span>
          <strong className="good-text">{compliantCount}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Non conformes", "Non-compliant")}</span>
          <strong className="bad-text">{nonCompliantCount}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Indéterminés / Vérif.", "Unknown / Pending")}</span>
          <strong>{unknownCount}</strong>
        </article>
        <article className="panel metric">
          <span>FPS / {t("Latence", "Latency")}</span>
          <strong>
            {output?.fps ? `${output.fps.toFixed(1)}` : "—"}
            <small className="metric-sub">
              {output?.latency_ms
                ? ` · ${Math.round(output.latency_ms)} ms`
                : ""}
            </small>
          </strong>
        </article>
      </div>

      <div className="live-grid">
        <section className="panel media">
          {active ? (
            <img
              src={`${api}/live/sessions/${id}/stream`}
              alt={t("Flux annoté", "Annotated stream")}
            />
          ) : (
            <div className="empty live-empty">
              <Aperture size={38} />
              <p>{t("Caméra à l’arrêt", "Camera inactive")}</p>
              <small>
                {t(
                  "Sélectionnez un périphérique et cliquez sur Démarrer.",
                  "Select a camera device and click Start.",
                )}
              </small>
            </div>
          )}
        </section>

        <div className="side-stack">
          <section className="panel">
            <h2>{t("Personnes suivies", "Tracked workers")}</h2>
            <PeopleList people={people} t={t} />
          </section>

          <section className="panel">
            <h2>{t("Équipements détectés", "Detected equipment")}</h2>
            <PpeColorLegend counts={output?.equipment_counts} t={t} />
            {!Object.keys(output?.equipment_counts ?? {}).length ? (
              <div className="empty">
                {t("Aucun équipement détecté", "No detected equipment")}
              </div>
            ) : (
              Object.entries(output?.equipment_counts ?? {}).map(
                ([label, count]) => (
                  <div className="row" key={label}>
                    <span>{equipmentLabel(label, t)}</span>
                    <b>{count}</b>
                  </div>
                ),
              )
            )}
          </section>

          <section className="panel">
            <h2>
              <Bell size={16} /> {t("Alertes en direct", "Live alerts")}
            </h2>
            {!liveAlerts.length ? (
              <div className="empty">
                {t("Aucune alerte sur cette session", "No alerts in this session")}
              </div>
            ) : (
              liveAlerts.map((item) => (
                <div className="row" key={item.id}>
                  <span>
                    {item.resolved
                      ? t("Résolu", "Resolved")
                      : t("Violation", "Violation")}{" "}
                    · <b>{equipmentLabel(item.equipment, t)}</b>
                  </span>
                  <small>{item.at}</small>
                </div>
              ))
            )}
          </section>
        </div>
      </div>

      {status.data?.result.recording && status.data.status !== "RUNNING" && (
        <section className="panel media">
          <div className="panel-head">
            <h2>{t("Enregistrement de la session", "Session recording")}</h2>
            <a
              className="button secondary"
              href={`${api}/live/sessions/${id}/recording`}
              download={`safework-live-${id.slice(0, 8)}.mp4`}
            >
              {t("Télécharger MP4", "Download MP4")}
            </a>
          </div>
          <video controls src={`${api}/live/sessions/${id}/recording`} />
        </section>
      )}
    </>
  );
}
