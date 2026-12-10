import { useQuery } from "@tanstack/react-query";
import { ClipboardList, Cpu, Database, ShieldAlert } from "lucide-react";
import { NavLink } from "react-router-dom";
import {
  equipmentLabel,
  formatPercent,
  request,
  stageLabel,
} from "../api";
import {
  ComplianceStackedBar,
  DailyBarChart,
  HorizontalBarChart,
} from "../components/Charts";
import { Message, StatusBadge } from "../components/Common";
import type { Health, IncidentStats, Overview, Translate } from "../types";

export function OverviewPage({
  t,
  health,
}: {
  t: Translate;
  health?: Health;
}) {
  const { data, error, isPending } = useQuery({
    queryKey: ["overview"],
    queryFn: () => request<Overview>("/analytics/overview"),
    refetchInterval: 5000,
  });
  const distribution = useQuery({
    queryKey: ["incident-stats"],
    queryFn: () => request<IncidentStats>("/analytics/incidents"),
    refetchInterval: 5000,
  });

  if (error) return <Message error>{error.message}</Message>;
  if (isPending || !data) {
    return (
      <Message>
        {t("Chargement des statistiques…", "Loading statistics…")}
      </Message>
    );
  }

  const metrics = [
    [t("Sessions analysées", "Analyzed sessions"), data.sessions],
    [t("Incidents", "Incidents"), data.incidents],
    [t("Incidents ouverts", "Open incidents"), data.open_incidents],
    [
      t("Taux de conformité", "Compliance rate"),
      formatPercent(data.compliance_rate),
    ],
    [
      t("Part indéterminée", "Indeterminate share"),
      formatPercent(data.indeterminate_ratio),
    ],
  ];

  return (
    <>
      <div className="metrics">
        {metrics.map(([label, value]) => (
          <article className="panel metric" key={String(label)}>
            <span>{label}</span>
            <strong>{value}</strong>
          </article>
        ))}
      </div>

      <section className="panel status-strip">
        <div className="status-item">
          <Cpu size={18} />
          <div>
            <small>{t("Moteur IA", "AI Engine")}</small>
            <strong>
              {health?.weights_available
                ? `${health.model} (${stageLabel(health.stage, t)})`
                : t("Modèle non disponible", "Model unavailable")}
            </strong>
          </div>
        </div>
        <div className="status-item">
          <Database size={18} />
          <div>
            <small>{t("Base de données", "Database")}</small>
            <strong>
              {health?.database
                ? t("PostgreSQL connecté", "PostgreSQL connected")
                : t("Indisponible", "Unavailable")}
            </strong>
          </div>
        </div>
        <div className="status-item">
          <ShieldAlert size={18} />
          <div>
            <small>{t("Périphérique actif", "Active device")}</small>
            <strong>{(health?.device ?? "auto").toUpperCase()}</strong>
          </div>
        </div>
      </section>

      <div className="columns">
        <section className="panel">
          <h2>{t("Observations de conformité", "Compliance observations")}</h2>
          <ComplianceStackedBar observations={data.observations} t={t} />
          <p className="muted note">
            {t(
              "Le taux de conformité divise les observations conformes par (conformes + non conformes). Les situations indéterminées et en vérification sont exclues du dénominateur et présentées séparément.",
              "Compliance rate equals compliant / (compliant + non-compliant). Indeterminate and pending observations are excluded from the denominator and displayed separately.",
            )}
          </p>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>{t("Dernières analyses", "Recent analyses")}</h2>
            <NavLink className="link" to="/analytics">
              {t("Voir les statistiques", "View analytics")}
            </NavLink>
          </div>
          {data.recent.length === 0 ? (
            <div className="empty">
              <ClipboardList size={30} />
              <p>{t("Aucune analyse enregistrée", "No recorded analyses")}</p>
            </div>
          ) : (
            data.recent.slice(0, 6).map((item) => (
              <div className="row" key={item.id}>
                <div>
                  <strong>{item.name}</strong>
                  <small className="block">
                    {item.source} · {new Date(item.created_at).toLocaleString()}
                  </small>
                </div>
                <StatusBadge status={item.status} t={t} />
              </div>
            ))
          )}
        </section>
      </div>

      <div className="columns">
        <section className="panel">
          <div className="panel-head">
            <h2>{t("Derniers incidents", "Recent incidents")}</h2>
            <NavLink className="link" to="/incidents">
              {t("Tout voir", "View all")}
            </NavLink>
          </div>
          {!data.recent_incidents?.length ? (
            <div className="empty">
              {t("Aucun incident enregistré", "No recorded incidents")}
            </div>
          ) : (
            data.recent_incidents.slice(0, 6).map((item) => (
              <div className="row" key={item.id}>
                <div>
                  <strong>{equipmentLabel(item.equipment, t)}</strong>
                  <small className="block">
                    {new Date(item.created_at).toLocaleString()}
                  </small>
                </div>
                <div className="toolbar">
                  {item.evidence?.severity && (
                    <StatusBadge status={item.evidence.severity} t={t} />
                  )}
                  <StatusBadge status={item.status} t={t} />
                </div>
              </div>
            ))
          )}
        </section>

        <section className="panel">
          <h2>{t("Violations par équipement", "Violations by equipment")}</h2>
          <HorizontalBarChart
            data={Object.entries(distribution.data?.equipment ?? {}).map(
              ([key, value]) => ({ label: equipmentLabel(key, t), value }),
            )}
            emptyLabel={t("Aucun incident", "No incidents")}
            color="#dc2626"
          />
        </section>
      </div>

      <div className="columns">
        <section className="panel">
          <h2>{t("Évolution temporelle des incidents", "Incidents over time")}</h2>
          <DailyBarChart
            data={distribution.data?.daily ?? []}
            emptyLabel={t(
              "Aucune série temporelle disponible",
              "No time series data available",
            )}
          />
        </section>

        <section className="panel">
          <h2>{t("Sources analysées", "Analyzed sources")}</h2>
          <HorizontalBarChart
            data={Object.entries(data.sources).map(([key, value]) => ({
              label: key,
              value,
            }))}
            emptyLabel={t("Aucune source analysée", "No analyzed sources")}
          />
        </section>
      </div>
    </>
  );
}
