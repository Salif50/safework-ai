import { useQuery } from "@tanstack/react-query";
import {
  equipmentLabel,
  formatPercent,
  request,
} from "../api";
import {
  ComplianceStackedBar,
  DailyBarChart,
  HorizontalBarChart,
} from "../components/Charts";
import { Message, StatusBadge } from "../components/Common";
import type {
  IncidentStats,
  Overview,
  SessionMetric,
  Translate,
} from "../types";

export function AnalyticsPage({ t }: { t: Translate }) {
  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: () => request<Overview>("/analytics/overview"),
    refetchInterval: 5000,
  });
  const incidents = useQuery({
    queryKey: ["incident-stats"],
    queryFn: () => request<IncidentStats>("/analytics/incidents"),
    refetchInterval: 5000,
  });
  const sessions = useQuery({
    queryKey: ["analytics-sessions"],
    queryFn: () => request<SessionMetric[]>("/analytics/sessions"),
    refetchInterval: 5000,
  });

  if (overview.error) return <Message error>{overview.error.message}</Message>;
  if (overview.isPending || !overview.data) {
    return (
      <Message>
        {t("Chargement des analyses…", "Loading analytics…")}
      </Message>
    );
  }

  const data = overview.data;
  const totalObs = Object.values(data.observations).reduce((a, b) => a + b, 0);
  const avgLatency = (() => {
    const values = (sessions.data ?? [])
      .map((s) => s.latency_ms)
      .filter((v): v is number => typeof v === "number" && Number.isFinite(v));
    if (!values.length) return null;
    return values.reduce((a, b) => a + b, 0) / values.length;
  })();

  return (
    <>
      <div className="metrics">
        <article className="panel metric">
          <span>{t("Observations totales", "Total observations")}</span>
          <strong>{totalObs}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Taux de conformité", "Compliance rate")}</span>
          <strong>{formatPercent(data.compliance_rate)}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Part indéterminée", "Indeterminate share")}</span>
          <strong>{formatPercent(data.indeterminate_ratio)}</strong>
        </article>
        <article className="panel metric">
          <span>{t("Latence moyenne récente", "Recent mean latency")}</span>
          <strong>
            {avgLatency != null ? `${Math.round(avgLatency)} ms` : "—"}
          </strong>
        </article>
      </div>

      <div className="columns">
        <section className="panel">
          <h2>{t("Répartition de conformité", "Compliance breakdown")}</h2>
          <ComplianceStackedBar observations={data.observations} t={t} />
        </section>

        <section className="panel">
          <h2>{t("Évolution des incidents (14 jours)", "Incidents trend (14 days)")}</h2>
          <DailyBarChart
            data={incidents.data?.daily ?? []}
            emptyLabel={t("Aucun incident enregistré", "No recorded incidents")}
          />
        </section>
      </div>

      <div className="columns">
        <section className="panel">
          <h2>{t("Violations par EPI", "Violations by PPE")}</h2>
          <HorizontalBarChart
            data={Object.entries(incidents.data?.equipment ?? {}).map(
              ([key, value]) => ({ label: equipmentLabel(key, t), value }),
            )}
            emptyLabel={t("Aucune violation", "No violations")}
            color="#dc2626"
          />
        </section>

        <section className="panel">
          <h2>{t("Incidents par statut", "Incidents by status")}</h2>
          <HorizontalBarChart
            data={Object.entries(incidents.data?.by_status ?? {}).map(
              ([key, value]) => ({ label: key, value }),
            )}
            emptyLabel={t("Aucun incident", "No incidents")}
            color="#d97706"
          />
        </section>
      </div>

      <section className="panel">
        <h2>{t("Performance des sessions récentes", "Recent session performance")}</h2>
        {!sessions.data?.length ? (
          <div className="empty">
            {t("Aucune session terminée", "No completed sessions")}
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{t("Session", "Session")}</th>
                  <th>{t("Source", "Source")}</th>
                  <th>{t("Modèle", "Model")}</th>
                  <th>{t("Frames", "Frames")}</th>
                  <th>FPS</th>
                  <th>{t("Latence", "Latency")}</th>
                  <th>{t("Périphérique", "Device")}</th>
                  <th>{t("Statut", "Status")}</th>
                </tr>
              </thead>
              <tbody>
                {sessions.data.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.name}</strong>
                      <small className="block">
                        {new Date(item.created_at).toLocaleString()}
                      </small>
                    </td>
                    <td>{item.source}</td>
                    <td>{item.model}</td>
                    <td>{item.frames}</td>
                    <td>{item.fps != null ? item.fps.toFixed(1) : "—"}</td>
                    <td>
                      {item.latency_ms != null
                        ? `${Math.round(item.latency_ms)} ms`
                        : "—"}
                    </td>
                    <td>{item.device ?? "—"}</td>
                    <td>
                      <StatusBadge status={item.status} t={t} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
