import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Eye, Trash2, X } from "lucide-react";
import { useState } from "react";
import {
  api,
  equipmentLabel,
  observationLabel,
  request,
  requestWithTotal,
} from "../api";
import { AnalysisBriefing } from "../components/AnalysisBriefing";
import { Message, PeopleList, StatusBadge } from "../components/Common";
import type { Session, Translate } from "../types";

export function HistoryPage({
  t,
  language,
}: {
  t: Translate;
  language: string;
}) {
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [order, setOrder] = useState<"newest" | "oldest">("newest");
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const cache = useQueryClient();

  const list = useQuery({
    queryKey: ["sessions-history", source, status, search, order, offset],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: "20",
        offset: String(offset),
        order,
      });
      if (source) params.set("source", source);
      if (status) params.set("status", status);
      if (search) params.set("query", search);
      return requestWithTotal<Session[]>("/sessions?" + params.toString());
    },
    refetchInterval: 8000,
  });

  const detail = useQuery({
    queryKey: ["session-detail", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => request<Session>("/sessions/" + selectedId),
  });

  const remove = useMutation({
    mutationFn: (id: string) => request("/sessions/" + id, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedId(null);
      void cache.invalidateQueries({ queryKey: ["sessions-history"] });
      void cache.invalidateQueries({ queryKey: ["overview"] });
      void cache.invalidateQueries({ queryKey: ["analytics-sessions"] });
    },
  });

  const items = list.data?.data ?? [];
  const total = list.data?.total ?? 0;

  return (
    <>
      <section className="panel">
        <div className="toolbar">
          <label>
            {t("Rechercher", "Search")}
            <input
              type="search"
              maxLength={80}
              placeholder={t("Nom de fichier ou caméra…", "File or camera name…")}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
            />
          </label>
          <label>
            {t("Source", "Source")}
            <select
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">{t("Toutes", "All")}</option>
              <option value="image">{t("Image", "Image")}</option>
              <option value="video">{t("Vidéo", "Video")}</option>
              <option value="live">{t("Webcam", "Webcam")}</option>
              <option value="rtsp">RTSP / IP</option>
            </select>
          </label>
          <label>
            {t("Statut", "Status")}
            <select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">{t("Tous", "All")}</option>
              {["COMPLETED", "STOPPED", "RUNNING", "CANCELLED", "FAILED"].map(
                (st) => (
                  <option key={st} value={st}>
                    {observationLabel(st, t)}
                  </option>
                ),
              )}
            </select>
          </label>
          <label>
            {t("Tri", "Sort")}
            <select
              value={order}
              onChange={(e) => setOrder(e.target.value as "newest" | "oldest")}
            >
              <option value="newest">{t("Plus récentes", "Newest")}</option>
              <option value="oldest">{t("Plus anciennes", "Oldest")}</option>
            </select>
          </label>
        </div>

        {(list.error || remove.error) && (
          <Message error>
            {list.error?.message ?? remove.error?.message}
          </Message>
        )}

        <p className="muted top-gap">
          {total} {t("session(s) enregistrée(s)", "recorded session(s)")}
        </p>

        {items.length === 0 ? (
          <div className="empty">
            {t("Aucune session trouvée", "No matching sessions")}
          </div>
        ) : (
          <div className="table-wrap top-gap">
            <table>
              <thead>
                <tr>
                  <th>{t("Session", "Session")}</th>
                  <th>{t("Source", "Source")}</th>
                  <th>{t("Modèle", "Model")}</th>
                  <th>{t("Incidents", "Incidents")}</th>
                  <th>{t("Latence", "Latency")}</th>
                  <th>{t("Statut", "Status")}</th>
                  <th>{t("Actions", "Actions")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.name}</strong>
                      <small className="block">
                        {new Date(item.created_at).toLocaleString()}
                      </small>
                    </td>
                    <td>{item.source.toUpperCase()}</td>
                    <td>{item.model}</td>
                    <td>
                      <strong
                        className={
                          (item.incident_count ?? 0) > 0 ? "bad-text" : undefined
                        }
                      >
                        {item.incident_count ?? 0}
                      </strong>
                    </td>
                    <td>
                      {item.result?.latency_ms != null
                        ? `${Math.round(item.result.latency_ms)} ms`
                        : "—"}
                    </td>
                    <td>
                      <StatusBadge status={item.status} t={t} />
                    </td>
                    <td>
                      <div className="toolbar">
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => setSelectedId(item.id)}
                          title={t("Consulter", "Inspect")}
                        >
                          <Eye size={14} />
                        </button>
                        <a
                          className="button secondary"
                          href={`${api}/reports/sessions/${item.id}?format=pdf&lang=${language}`}
                          download={`safework-${item.id.slice(0, 8)}.pdf`}
                          title="PDF"
                        >
                          <Download size={14} />
                        </a>
                        {item.status !== "RUNNING" && (
                          <button
                            type="button"
                            className="secondary"
                            disabled={remove.isPending}
                            onClick={() => remove.mutate(item.id)}
                            title={t("Supprimer", "Delete")}
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="toolbar top-gap">
          <button
            className="secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - 20))}
          >
            {t("Précédent", "Previous")}
          </button>
          <button
            className="secondary"
            disabled={offset + items.length >= total}
            onClick={() => setOffset(offset + 20)}
          >
            {t("Suivant", "Next")}
          </button>
        </div>
      </section>

      {selectedId && detail.data && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>
                {detail.data.name} · {detail.data.source.toUpperCase()}
              </h2>
              <small className="muted">
                {new Date(detail.data.created_at).toLocaleString()} ·{" "}
                {detail.data.model}
                {detail.data.result?.blur_faces
                  ? ` · ${t("Visages floutés (RGPD)", "Faces blurred (GDPR)")}`
                  : ""}
              </small>
            </div>
            <button
              className="secondary"
              onClick={() => setSelectedId(null)}
              aria-label={t("Fermer", "Close")}
            >
              <X size={16} />
            </button>
          </div>

          <div className="top-gap">
            <AnalysisBriefing
              source={detail.data.source}
              status={detail.data.status}
              result={detail.data.result}
              incidents={detail.data.incidents}
              language={language}
              t={t}
            />
          </div>

          <div className="columns top-gap">
            <div className="media">
              {detail.data.source === "image" &&
              detail.data.status === "COMPLETED" ? (
                <img
                  src={`${api}/analysis/images/${detail.data.id}/result`}
                  alt={detail.data.name}
                />
              ) : (detail.data.source === "video" ||
                  detail.data.result?.recording) &&
                detail.data.status !== "RUNNING" ? (
                <video
                  controls
                  src={`${api}/analysis/videos/${detail.data.id}/result`}
                />
              ) : (
                <div className="empty">
                  {t(
                    "Aucun média annoté sauvegardé pour cette session",
                    "No annotated media stored for this session",
                  )}
                </div>
              )}
            </div>

            <div>
              <h3>{t("Incidents liés", "Linked incidents")}</h3>
              {!detail.data.incidents?.length ? (
                <div className="empty">
                  {t("Aucun incident enregistré", "No recorded incidents")}
                </div>
              ) : (
                detail.data.incidents.map((inc) => (
                  <div className="row" key={inc.id}>
                    <div>
                      <strong>{equipmentLabel(inc.equipment, t)}</strong>
                      <small className="block">
                        {inc.evidence?.confidence != null
                          ? `${Math.round(inc.evidence.confidence * 100)}%`
                          : "—"}
                        {inc.evidence?.timestamp != null
                          ? ` · t=${inc.evidence.timestamp.toFixed(1)}s`
                          : ` · ${t("Ponctuel", "Point-in-time")}`}
                      </small>
                    </div>
                    <div className="toolbar">
                      {inc.evidence?.severity && (
                        <StatusBadge status={inc.evidence.severity} t={t} />
                      )}
                      <StatusBadge status={inc.status} t={t} />
                    </div>
                  </div>
                ))
              )}

              <h3 className="top-gap">
                {t("Dernière observation", "Latest observation")}
              </h3>
              <PeopleList people={detail.data.result?.people} t={t} />

              <div className="toolbar top-gap">
                {["pdf", "json", "csv"].map((format) => (
                  <a
                    className="button secondary"
                    key={format}
                    href={`${api}/reports/sessions/${detail.data!.id}?format=${format}&lang=${language}`}
                    download={`safework-${detail.data!.id.slice(0, 8)}.${format}`}
                  >
                    <Download size={14} /> {format.toUpperCase()}
                  </a>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </>
  );
}
