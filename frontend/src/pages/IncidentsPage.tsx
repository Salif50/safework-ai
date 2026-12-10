import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Download, Eye, X } from "lucide-react";
import { useState } from "react";
import {
  api,
  equipmentLabel,
  formatDuration,
  json,
  request,
  requestWithTotal,
} from "../api";
import { Message, StatusBadge } from "../components/Common";
import type { Incident, Translate } from "../types";

export function IncidentsPage({
  t,
  language,
}: {
  t: Translate;
  language: string;
}) {
  const [status, setStatus] = useState("");
  const [equipment, setEquipment] = useState("");
  const [order, setOrder] = useState<"newest" | "oldest">("newest");
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const cache = useQueryClient();

  const list = useQuery({
    queryKey: ["incidents", status, equipment, order, offset, search],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: "25",
        offset: String(offset),
        order,
      });
      if (status) params.set("status", status);
      if (equipment) params.set("equipment", equipment);
      if (search) params.set("query", search);
      return requestWithTotal<Incident[]>("/incidents?" + params.toString());
    },
  });

  const detail = useQuery({
    queryKey: ["incident", selectedId],
    enabled: Boolean(selectedId),
    queryFn: () => request<Incident>("/incidents/" + selectedId),
  });

  const update = useMutation({
    mutationFn: (data: { id: string; status: string; comment: string }) =>
      request(
        "/incidents/" + data.id,
        json("PATCH", { status: data.status, comment: data.comment }),
      ),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["incidents"] });
      void cache.invalidateQueries({ queryKey: ["incident", selectedId] });
      void cache.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const archive = useMutation({
    mutationFn: (id: string) =>
      request("/incidents/" + id, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedId(null);
      void cache.invalidateQueries({ queryKey: ["incidents"] });
      void cache.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const statuses = ["OPEN", "ACKNOWLEDGED", "RESOLVED", "FALSE_POSITIVE"];
  const equipments = [
    "helmet",
    "vest",
    "gloves",
    "boots",
    "goggles",
    "forklift_proximity",
    "zone_intrusion",
  ];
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
              placeholder={t("EPI, commentaire…", "PPE, comment…")}
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setOffset(0);
              }}
            />
          </label>
          <label>
            {t("Statut", "Status")}
            <select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setOffset(0);
              }}
            >
              <option value="">{t("Tous", "All")}</option>
              {statuses.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("Équipement", "Equipment")}
            <select
              value={equipment}
              onChange={(event) => {
                setEquipment(event.target.value);
                setOffset(0);
              }}
            >
              <option value="">{t("Tous", "All")}</option>
              {equipments.map((item) => (
                <option key={item} value={item}>
                  {equipmentLabel(item, t)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("Tri", "Sort")}
            <select
              value={order}
              onChange={(event) =>
                setOrder(event.target.value as "newest" | "oldest")
              }
            >
              <option value="newest">{t("Plus récents", "Newest")}</option>
              <option value="oldest">{t("Plus anciens", "Oldest")}</option>
            </select>
          </label>
          <div className="toolbar push-right">
            <a
              className="button secondary"
              href={`${api}/reports/incidents?format=csv`}
              download="incidents.csv"
            >
              <Download size={14} /> CSV
            </a>
            <a
              className="button secondary"
              href={`${api}/reports/incidents?format=pdf&lang=${language}`}
              download="incidents.pdf"
            >
              <Download size={14} /> PDF
            </a>
          </div>
        </div>

        {(list.error || update.error || archive.error) && (
          <Message error>
            {list.error?.message ??
              update.error?.message ??
              archive.error?.message}
          </Message>
        )}

        <p className="muted top-gap">
          {total} {t("incident(s) correspondant(s)", "matching incident(s)")}
        </p>

        {items.length === 0 && (
          <div className="empty">{t("Aucun incident", "No incidents")}</div>
        )}

        {items.map((item) => {
          const canArchive =
            item.status === "RESOLVED" || item.status === "FALSE_POSITIVE";
          return (
            <form
              className="row incident"
              key={item.id}
              onSubmit={(event) => {
                event.preventDefault();
                const values = new FormData(event.currentTarget);
                update.mutate({
                  id: item.id,
                  status: String(values.get("status")),
                  comment: String(values.get("comment")),
                });
              }}
            >
              <div>
                <div className="toolbar">
                  <b>{equipmentLabel(item.equipment, t)}</b>
                  {item.evidence?.severity && (
                    <StatusBadge status={item.evidence.severity} t={t} />
                  )}
                  <StatusBadge status={item.status} t={t} />
                </div>
                <small>
                  {new Date(item.created_at).toLocaleString()}
                  {item.evidence?.timestamp != null
                    ? ` · t=${item.evidence.timestamp.toFixed(1)}s`
                    : item.evidence?.observation_type === "point_in_time"
                      ? ` · ${t("Image statique", "Static image")}`
                      : ""}
                  {item.evidence?.confidence != null
                    ? ` · ${Math.round(item.evidence.confidence * 100)}%`
                    : ""}
                </small>
              </div>
              <select
                name="status"
                aria-label={t("Statut", "Status")}
                defaultValue={item.status}
              >
                {statuses.map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
              <input
                name="comment"
                aria-label={t("Commentaire", "Comment")}
                placeholder={t("Commentaire du responsable", "Supervisor note")}
                maxLength={2000}
                defaultValue={item.comment}
              />
              <div className="toolbar">
                <button disabled={update.isPending}>
                  {t("Enregistrer", "Save")}
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setSelectedId(item.id)}
                  title={t("Détails", "Details")}
                >
                  <Eye size={15} />
                </button>
                {canArchive && (
                  <button
                    type="button"
                    className="secondary"
                    disabled={archive.isPending}
                    onClick={() => archive.mutate(item.id)}
                    title={t("Archiver", "Archive")}
                  >
                    <Archive size={15} />
                  </button>
                )}
              </div>
            </form>
          );
        })}

        <div className="toolbar top-gap">
          <button
            className="secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - 25))}
          >
            {t("Précédent", "Previous")}
          </button>
          <button
            className="secondary"
            disabled={offset + items.length >= total}
            onClick={() => setOffset(offset + 25)}
          >
            {t("Suivant", "Next")}
          </button>
        </div>
      </section>

      {selectedId && detail.data && (
        <section className="panel">
          <div className="panel-head">
            <h2>
              {t("Détail de l’incident", "Incident details")} ·{" "}
              {equipmentLabel(detail.data.equipment, t)}
            </h2>
            <button
              className="secondary"
              onClick={() => setSelectedId(null)}
              aria-label={t("Fermer", "Close")}
            >
              <X size={16} />
            </button>
          </div>
          <div className="columns">
            <div>
              <div className="row">
                <span>ID</span>
                <small>{detail.data.id}</small>
              </div>
              <div className="row">
                <span>{t("Statut", "Status")}</span>
                <StatusBadge status={detail.data.status} t={t} />
              </div>
              <div className="row">
                <span>{t("Sévérité", "Severity")}</span>
                <StatusBadge
                  status={detail.data.evidence?.severity ?? "WARNING"}
                  t={t}
                />
              </div>
              <div className="row">
                <span>{t("Source", "Source")}</span>
                <b>
                  {detail.data.session?.source ??
                    detail.data.evidence?.source ??
                    "—"}{" "}
                  {detail.data.session?.name
                    ? `(${detail.data.session.name})`
                    : ""}
                </b>
              </div>
              <div className="row">
                <span>{t("Modèle", "Model")}</span>
                <b>
                  {detail.data.session?.model ??
                    detail.data.evidence?.model ??
                    "—"}
                </b>
              </div>
              <div className="row">
                <span>
                  {detail.data.evidence?.track_id != null
                    ? t("Suivi temporaire", "Temporary track ID")
                    : t("Type d’observation", "Observation type")}
                </span>
                <b>
                  {detail.data.evidence?.track_id != null
                    ? `#${detail.data.evidence.track_id}`
                    : detail.data.evidence?.person_index != null
                      ? `${t("Image statique · Personne", "Static image · Person")} #${detail.data.evidence.person_index}`
                      : t("Image statique (ponctuelle)", "Static image (point-in-time)")}
                </b>
              </div>
              <div className="row">
                <span>{t("Horodatage vidéo", "Video timestamp")}</span>
                <b>
                  {detail.data.evidence?.timestamp != null
                    ? `${detail.data.evidence.timestamp.toFixed(2)} s`
                    : "—"}
                </b>
              </div>
              <div className="row">
                <span>{t("Durée", "Duration")}</span>
                <b>{formatDuration(detail.data.evidence?.duration)}</b>
              </div>
              <div className="row">
                <span>{t("Confiance", "Confidence")}</span>
                <b>
                  {detail.data.evidence?.confidence != null
                    ? `${Math.round(detail.data.evidence.confidence * 100)}%`
                    : "—"}
                </b>
              </div>
            </div>
            <div className="media">
              {detail.data.evidence?.snapshot ? (
                <img
                  src={`${api}/incidents/${detail.data.id}/snapshot`}
                  alt={t("Capture d’incident", "Incident snapshot")}
                />
              ) : (
                <div className="empty">
                  {t(
                    "Aucune capture enregistrée pour cet incident",
                    "No snapshot recorded for this incident",
                  )}
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </>
  );
}
