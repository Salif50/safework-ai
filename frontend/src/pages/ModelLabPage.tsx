import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Database,
  Download,
  Gauge,
  Play,
  Square,
  Terminal,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  api,
  formatBytes,
  json,
  request,
  stageLabel,
} from "../api";
import { Message, StatusBadge } from "../components/Common";
import type {
  ActiveLearningSummary,
  BenchmarkResult,
  Experiment,
  ModelOption,
  ToastMessage,
  TrainingJobItem,
  Translate,
} from "../types";

export function ModelLabPage({
  t,
  pushToast,
}: {
  t: Translate;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}) {
  const cache = useQueryClient();
  const [selectedExp, setSelectedExp] = useState<string | null>(null);
  const [showLogsFor, setShowLogsFor] = useState<string | null>(null);
  const [smokeMode, setSmokeMode] = useState(true);
  const [epochs, setEpochs] = useState(5);
  const [imgsz, setImgsz] = useState<320 | 480 | 640 | 800>(640);
  const [batch, setBatch] = useState(8);
  const [alStatuses, setAlStatuses] = useState<string[]>([
    "FALSE_POSITIVE",
    "RESOLVED",
    "ACKNOWLEDGED",
  ]);

  const activeLearning = useQuery({
    queryKey: ["active-learning"],
    queryFn: () => request<ActiveLearningSummary>("/active-learning/summary"),
    refetchInterval: 8000,
  });

  const exportActiveLearning = useMutation({
    mutationFn: () =>
      request<{ export_id: string; samples: number }>(
        "/active-learning/export",
        json("POST", { statuses: alStatuses }),
      ),
    onSuccess: (res) => {
      void cache.invalidateQueries({ queryKey: ["active-learning"] });
      pushToast({
        severity: "INFO",
        title: t("Dataset Active Learning exporté", "Active Learning dataset exported"),
        detail: `${res.export_id} · ${res.samples} ${t("échantillons", "samples")}`,
      });
    },
  });

  const activeModel = useQuery({
    queryKey: ["active-model"],
    queryFn: () => request<ModelOption | null>("/models/active"),
    refetchInterval: 5000,
  });

  const choices = useQuery({
    queryKey: ["model-options"],
    queryFn: () => request<ModelOption[]>("/models"),
    refetchInterval: 5000,
  });

  const experiments = useQuery({
    queryKey: ["experiments"],
    queryFn: () => request<Experiment[]>("/models/experiments"),
    refetchInterval: 4000,
  });

  const trainingJobs = useQuery({
    queryKey: ["training-jobs"],
    queryFn: () => request<TrainingJobItem[]>("/training/jobs"),
    refetchInterval: 4000,
  });

  const logs = useQuery({
    queryKey: ["experiment-logs", showLogsFor],
    enabled: Boolean(showLogsFor),
    queryFn: () =>
      request<{ experiment: string; lines: string[] }>(
        `/models/experiments/${encodeURIComponent(showLogsFor!)}/logs?tail=80`,
      ),
    refetchInterval: 4000,
  });

  const activate = useMutation({
    mutationFn: (modelId: string) =>
      request<ModelOption>(`/models/${encodeURIComponent(modelId)}/activate`, {
        method: "POST",
      }),
    onSuccess: (updated) => {
      void cache.invalidateQueries({ queryKey: ["health"] });
      void cache.invalidateQueries({ queryKey: ["active-model"] });
      void cache.invalidateQueries({ queryKey: ["model-options"] });
      void cache.invalidateQueries({ queryKey: ["notifications"] });
      pushToast({
        severity: "INFO",
        title: t("Modèle activé", "Model activated"),
        detail: updated?.name,
      });
    },
  });

  const benchmark = useMutation({
    mutationFn: (modelId: string) =>
      request<BenchmarkResult>(
        `/models/${encodeURIComponent(modelId)}/benchmark?runs=15`,
        { method: "POST" },
      ),
    onSuccess: (report) => {
      void cache.invalidateQueries({ queryKey: ["experiments"] });
      void cache.invalidateQueries({ queryKey: ["model-options"] });
      pushToast({
        severity: "INFO",
        title: t("Benchmark terminé", "Benchmark completed"),
        detail: `${report.median_ms.toFixed(1)} ms · ${report.mean_fps.toFixed(1)} FPS (${report.device})`,
      });
    },
  });

  const launchTraining = useMutation({
    mutationFn: () =>
      request<{ id: string }>("/training/jobs", {
        ...json("POST", {
          epochs,
          imgsz,
          batch,
          patience: 20,
          device: "auto",
          smoke: smokeMode,
        }),
      }),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["training-jobs"] });
      pushToast({
        severity: "INFO",
        title: t("Entraînement démarré", "Training started"),
      });
    },
  });

  const cancelTraining = useMutation({
    mutationFn: (jobId: string) =>
      request(`/training/jobs/${jobId}/cancel`, { method: "POST" }),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["training-jobs"] });
    },
  });

  function onLaunch(event: FormEvent) {
    event.preventDefault();
    launchTraining.mutate();
  }

  const active = activeModel.data;
  const inspected =
    experiments.data?.find((e) => e.name === selectedExp) ??
    experiments.data?.[0];

  const comparableModels = (choices.data ?? []).filter(
    (m) =>
      Object.keys(m.test_metrics ?? {}).length > 0 ||
      Object.keys(m.metrics ?? {}).length > 0,
  );

  return (
    <>
      <section className="panel">
        <div className="panel-head">
          <h2>{t("Modèle actif", "Active model")}</h2>
          {active && (
            <div className="toolbar">
              <StatusBadge status={active.stage} t={t} />
              <button
                className="secondary"
                disabled={benchmark.isPending}
                onClick={() => benchmark.mutate(active.id)}
              >
                <Gauge size={15} />{" "}
                {benchmark.isPending
                  ? t("Benchmark en cours…", "Benchmarking…")
                  : t("Lancer un benchmark", "Run benchmark")}
              </button>
            </div>
          )}
        </div>

        {!active ? (
          <Message error>
            {t(
              "Aucun checkpoint EPI chargé. Exécutez make train puis make publish-model ou sélectionnez une expérience locale validée ci-dessous.",
              "No PPE checkpoint loaded. Run make train then make publish-model or select a validated local experiment below.",
            )}
          </Message>
        ) : (
          <div className="model-meta">
            <div>
              <small>{t("Nom / Fichier", "Name / File")}</small>
              <strong>{active.name}</strong>
            </div>
            <div>
              <small>{t("Statut", "Stage")}</small>
              <strong>{stageLabel(active.stage, t)}</strong>
            </div>
            <div>
              <small>{t("Périphérique", "Device")}</small>
              <strong>{(active.device ?? "auto").toUpperCase()}</strong>
            </div>
            <div>
              <small>{t("Dataset", "Dataset")}</small>
              <strong>{active.dataset ?? "Construction-PPE"}</strong>
            </div>
            <div>
              <small>{t("Taille", "Size")}</small>
              <strong>{formatBytes(active.bytes)}</strong>
            </div>
            <div>
              <small>{t("Expérience", "Experiment")}</small>
              <strong>{active.experiment ?? "—"}</strong>
            </div>
            {active.sha256 && (
              <div>
                <small>SHA-256</small>
                <code>{active.sha256.slice(0, 16)}…</code>
              </div>
            )}
            {active.classes && active.classes.length > 0 && (
              <div className="span-full">
                <small>
                  {t("Classes détectées", "Detected classes")} (
                  {active.classes.length})
                </small>
                <div className="equip-tags">
                  {active.classes.map((cls) => (
                    <span className="equip-tag present" key={cls}>
                      {cls}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
        {activate.error && <Message error>{activate.error.message}</Message>}
        {benchmark.error && <Message error>{benchmark.error.message}</Message>}
      </section>

      <section className="panel">
        <h2>
          {t(
            "Sélection et comparaison des modèles locaux validés",
            "Validated local model selection & comparison",
          )}
        </h2>
        {!choices.data?.length ? (
          <div className="empty">
            {t("Aucun modèle local validé disponible", "No validated local models")}
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("Modèle", "Model")}</th>
                  <th>{t("Statut", "Stage")}</th>
                  <th>{t("Taille", "Size")}</th>
                  <th>mAP@50</th>
                  <th>mAP@50–95</th>
                  <th>Precision / Recall</th>
                  <th>Benchmark</th>
                  <th>{t("Action", "Action")}</th>
                </tr>
              </thead>
              <tbody>
                {choices.data.map((item) => {
                  const m =
                    Object.keys(item.test_metrics ?? {}).length > 0
                      ? item.test_metrics!
                      : (item.metrics ?? {});
                  const map50 = m["metrics/mAP50(B)"];
                  const map95 = m["metrics/mAP50-95(B)"];
                  const prec = m["metrics/precision(B)"];
                  const rec = m["metrics/recall(B)"];
                  return (
                    <tr key={item.id}>
                      <td>
                        <strong>{item.name}</strong>
                        {item.experiment && (
                          <small className="block">{item.experiment}</small>
                        )}
                      </td>
                      <td>
                        <StatusBadge status={item.stage} t={t} />
                      </td>
                      <td>{formatBytes(item.bytes)}</td>
                      <td>{map50 != null ? map50.toFixed(3) : "—"}</td>
                      <td>{map95 != null ? map95.toFixed(3) : "—"}</td>
                      <td>
                        {prec != null && rec != null
                          ? `${prec.toFixed(3)} / ${rec.toFixed(3)}`
                          : "—"}
                      </td>
                      <td>
                        {item.benchmark
                          ? `${item.benchmark.median_ms.toFixed(1)} ms (${item.benchmark.mean_fps.toFixed(0)} FPS)`
                          : "—"}
                      </td>
                      <td>
                        {item.active ? (
                          <span className="pill">
                            <CheckCircle2 size={14} /> {t("Actif", "Active")}
                          </span>
                        ) : (
                          <button
                            className="secondary"
                            disabled={activate.isPending}
                            onClick={() => activate.mutate(item.id)}
                          >
                            {t("Activer", "Activate")}
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {comparableModels.length === 0 && (
          <p className="muted note">
            {t(
              "Aucune métrique finale disponible pour comparaison pour le moment.",
              "No final metrics available for comparison yet.",
            )}
          </p>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>{t("Expériences et rapports scientifiques", "Experiments & evaluation")}</h2>
          {experiments.data && experiments.data.length > 0 && (
            <select
              aria-label={t("Expérience", "Experiment")}
              value={inspected?.name ?? ""}
              onChange={(e) => setSelectedExp(e.target.value)}
            >
              {experiments.data.map((exp) => (
                <option key={exp.name} value={exp.name}>
                  {exp.name} ({exp.epochs_completed} epochs)
                </option>
              ))}
            </select>
          )}
        </div>

        {!inspected ? (
          <div className="empty">
            {t("Aucune expérience enregistrée", "No recorded experiments")}
          </div>
        ) : (
          <>
            <div className="toolbar">
              <StatusBadge
                status={
                  inspected.is_smoke
                    ? "smoke"
                    : Object.keys(inspected.test_metrics).length > 0
                      ? "evaluated"
                      : "provisional"
                }
                t={t}
              />
              <span>
                {inspected.epochs_completed} epochs ·{" "}
                {formatBytes(inspected.bytes)}
              </span>
              <button
                className="secondary"
                onClick={() =>
                  setShowLogsFor(
                    showLogsFor === inspected.name ? null : inspected.name,
                  )
                }
              >
                <Terminal size={14} /> {t("Logs", "Logs")}
              </button>
              {inspected.artifacts.map((artifact) => (
                <a
                  key={artifact}
                  className="button secondary"
                  href={`${api}/models/experiments/${encodeURIComponent(inspected.name)}/artifacts/${artifact}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {artifact}
                </a>
              ))}
            </div>

            {showLogsFor === inspected.name && logs.data && (
              <pre className="log-box">
                {logs.data.lines.length
                  ? logs.data.lines.join("\n")
                  : t("Aucun journal disponible.", "No logs available.")}
              </pre>
            )}

            <div className="columns top-gap">
              {inspected.artifacts.includes("results.png") && (
                <div className="media">
                  <h3>{t("Courbes d’entraînement", "Training curves")}</h3>
                  <img
                    src={`${api}/models/experiments/${encodeURIComponent(inspected.name)}/artifacts/results.png`}
                    alt="Training curves"
                  />
                </div>
              )}
              {(inspected.artifacts.includes(
                "test-evaluation/confusion_matrix_normalized.png",
              ) ||
                inspected.artifacts.includes("confusion_matrix.png")) && (
                <div className="media">
                  <h3>{t("Matrice de confusion", "Confusion matrix")}</h3>
                  <img
                    src={`${api}/models/experiments/${encodeURIComponent(inspected.name)}/artifacts/${
                      inspected.artifacts.includes(
                        "test-evaluation/confusion_matrix_normalized.png",
                      )
                        ? "test-evaluation/confusion_matrix_normalized.png"
                        : "confusion_matrix.png"
                    }`}
                    alt="Confusion matrix"
                  />
                </div>
              )}
            </div>

            {Object.keys(inspected.test_classes).length > 0 && (
              <div className="top-gap">
                <h3>
                  {t(
                    "Métriques par classe (jeu de test réservé)",
                    "Per-class metrics (reserved test split)",
                  )}
                </h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>{t("Classe", "Class")}</th>
                        <th>Precision</th>
                        <th>Recall</th>
                        <th>F1</th>
                        <th>mAP@50</th>
                        <th>mAP@50–95</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(inspected.test_classes).map(
                        ([cls, vals]) => (
                          <tr key={cls}>
                            <td>
                              <strong>{cls}</strong>
                            </td>
                            <td>{vals.precision.toFixed(3)}</td>
                            <td>{vals.recall.toFixed(3)}</td>
                            <td>{vals.f1.toFixed(3)}</td>
                            <td>{vals.mAP50.toFixed(3)}</td>
                            <td>{vals["mAP50-95"].toFixed(3)}</td>
                          </tr>
                        ),
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <h2>{t("Lancer un entraînement local", "Launch local training")}</h2>
        <form className="toolbar" onSubmit={onLaunch}>
          <label className="check">
            <input
              type="checkbox"
              checked={smokeMode}
              onChange={(e) => setSmokeMode(e.target.checked)}
            />
            {t("Mode smoke test (rapide)", "Smoke test mode (fast)")}
          </label>
          {!smokeMode && (
            <>
              <label>
                Epochs
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={epochs}
                  onChange={(e) => setEpochs(Number(e.target.value))}
                />
              </label>
              <label>
                imgsz
                <select
                  value={imgsz}
                  onChange={(e) =>
                    setImgsz(Number(e.target.value) as 320 | 480 | 640 | 800)
                  }
                >
                  {[320, 480, 640, 800].map((v) => (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Batch
                <input
                  type="number"
                  min={1}
                  max={32}
                  value={batch}
                  onChange={(e) => setBatch(Number(e.target.value))}
                />
              </label>
            </>
          )}
          <button disabled={launchTraining.isPending}>
            <Play size={14} /> {t("Démarrer", "Start")}
          </button>
        </form>
        {launchTraining.error && (
          <Message error>{launchTraining.error.message}</Message>
        )}

        {trainingJobs.data && trainingJobs.data.length > 0 && (
          <div className="top-gap">
            {trainingJobs.data.map((job) => (
              <div className="row" key={job.id}>
                <div>
                  <strong>{job.experiment ?? job.id.slice(0, 8)}</strong>
                  <small className="block">
                    {new Date(job.created_at).toLocaleString()} ·{" "}
                    {job.epochs_completed ?? 0} epochs
                    {job.error ? ` · ${job.error}` : ""}
                  </small>
                </div>
                <div className="toolbar">
                  <StatusBadge status={job.status} t={t} />
                  {job.status === "RUNNING" && (
                    <button
                      className="secondary"
                      disabled={cancelTraining.isPending}
                      onClick={() => cancelTraining.mutate(job.id)}
                    >
                      <Square size={14} /> {t("Annuler", "Cancel")}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>
            <Database size={18} />{" "}
            {t(
              "Active Learning — Export YOLO depuis les incidents",
              "Active Learning — YOLO Export from Incidents",
            )}
          </h2>
        </div>
        <p className="muted note">
          {t(
            "Transforme les incidents annotés par les responsables HSE (notamment les faux positifs) en dataset YOLO prêt pour la relecture et le ré-entraînement local.",
            "Exports supervisor-reviewed incidents (especially false positives) into a local YOLO dataset ready for relabeling and retraining.",
          )}
        </p>

        <div className="metrics compact-metrics top-gap">
          {(
            [
              ["FALSE_POSITIVE", t("Faux positifs", "False positives")],
              ["RESOLVED", t("Résolus", "Resolved")],
              ["ACKNOWLEDGED", t("Pris en charge", "Acknowledged")],
              ["OPEN", t("Ouverts", "Open")],
            ] as const
          ).map(([key, label]) => (
            <article className="panel metric" key={key}>
              <span>{label}</span>
              <strong>{activeLearning.data?.counts?.[key] ?? 0}</strong>
            </article>
          ))}
        </div>

        <div className="toolbar top-gap">
          {(["FALSE_POSITIVE", "RESOLVED", "ACKNOWLEDGED", "OPEN"] as const).map(
            (st) => (
              <label className="check" key={st}>
                <input
                  type="checkbox"
                  checked={alStatuses.includes(st)}
                  onChange={(e) =>
                    setAlStatuses((prev) =>
                      e.target.checked
                        ? [...prev, st]
                        : prev.filter((item) => item !== st),
                    )
                  }
                />
                {st}
              </label>
            ),
          )}
          <button
            type="button"
            disabled={
              exportActiveLearning.isPending || alStatuses.length === 0
            }
            onClick={() => exportActiveLearning.mutate()}
          >
            <Download size={14} />{" "}
            {t("Exporter dataset YOLO (ZIP)", "Export YOLO dataset (ZIP)")}
          </button>
        </div>

        {exportActiveLearning.error && (
          <Message error>{exportActiveLearning.error.message}</Message>
        )}

        {activeLearning.data && activeLearning.data.exports.length > 0 && (
          <div className="top-gap">
            {activeLearning.data.exports.map((exp) => (
              <div className="row" key={exp.export_id}>
                <div>
                  <strong>{exp.export_id}</strong>
                  <small className="block">
                    {exp.samples} {t("images", "images")} ·{" "}
                    {exp.false_positives} {t("faux positifs", "false positives")} ·{" "}
                    {formatBytes(exp.zip_bytes)}
                  </small>
                </div>
                {exp.zip_available && (
                  <a
                    className="button secondary"
                    href={`${api}/active-learning/download/${exp.export_id}`}
                    download={`${exp.export_id}.zip`}
                  >
                    <Download size={14} /> ZIP
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </>
  );
}
