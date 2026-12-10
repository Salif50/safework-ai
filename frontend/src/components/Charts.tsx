import type { Observations, Translate } from "../types";
import { observationLabel } from "../api";

const STATE_COLORS: Record<string, string> = {
  COMPLIANT: "#16a34a",
  NON_COMPLIANT: "#dc2626",
  PENDING: "#d97706",
  UNKNOWN: "#64748b",
};

export function ComplianceStackedBar({
  observations,
  t,
}: {
  observations: Observations;
  t: Translate;
}) {
  const entries = ["COMPLIANT", "NON_COMPLIANT", "PENDING", "UNKNOWN"].map(
    (key) => ({
      key,
      label: observationLabel(key, t),
      count: observations[key] ?? 0,
      color: STATE_COLORS[key],
    }),
  );
  const total = entries.reduce((sum, item) => sum + item.count, 0);
  if (total === 0) {
    return (
      <div className="empty">
        {t("Aucune observation enregistrée", "No recorded observations")}
      </div>
    );
  }
  return (
    <div className="chart-stack">
      <div
        className="stacked-bar"
        role="img"
        aria-label={t("Répartition de conformité", "Compliance distribution")}
      >
        {entries.map((item) =>
          item.count > 0 ? (
            <div
              key={item.key}
              style={{
                width: `${(item.count / total) * 100}%`,
                background: item.color,
              }}
              title={`${item.label}: ${item.count}`}
            />
          ) : null,
        )}
      </div>
      <div className="legend-grid">
        {entries.map((item) => (
          <div className="legend-item" key={item.key}>
            <span className="dot" style={{ background: item.color }} />
            <span>{item.label}</span>
            <b>{item.count}</b>
            <small>{((item.count / total) * 100).toFixed(1)}%</small>
          </div>
        ))}
      </div>
    </div>
  );
}

export function HorizontalBarChart({
  data,
  emptyLabel,
  color = "#059669",
}: {
  data: { label: string; value: number }[];
  emptyLabel: string;
  color?: string;
}) {
  if (!data.length) return <div className="empty">{emptyLabel}</div>;
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <div className="hbar-list">
      {data.map((item) => (
        <div className="hbar-row" key={item.label}>
          <div className="hbar-head">
            <span>{item.label}</span>
            <b>{item.value}</b>
          </div>
          <div className="hbar-track">
            <div
              className="hbar-fill"
              style={{
                width: `${Math.max(4, (item.value / max) * 100)}%`,
                background: color,
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

export function DailyBarChart({
  data,
  emptyLabel,
}: {
  data: { day: string; count: number }[];
  emptyLabel: string;
}) {
  if (!data.length) return <div className="empty">{emptyLabel}</div>;
  const recent = data.slice(-14);
  const max = Math.max(...recent.map((d) => d.count), 1);
  const width = 560;
  const height = 180;
  const padX = 28;
  const padY = 24;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;
  const step = plotW / recent.length;
  const barW = Math.min(28, Math.max(8, step * 0.58));

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="svg-chart"
      role="img"
      aria-label="Daily incidents timeline"
    >
      {[0, 0.5, 1].map((ratio) => {
        const y = padY + plotH * (1 - ratio);
        return (
          <g key={ratio}>
            <line
              x1={padX}
              x2={width - padX}
              y1={y}
              y2={y}
              stroke="var(--line)"
              strokeDasharray="3 3"
            />
            <text
              x={padX - 6}
              y={y + 4}
              textAnchor="end"
              fill="var(--muted)"
              fontSize="10"
            >
              {Math.round(max * ratio)}
            </text>
          </g>
        );
      })}
      {recent.map((item, idx) => {
        const barH = (item.count / max) * plotH;
        const x = padX + idx * step + (step - barW) / 2;
        const y = padY + plotH - barH;
        return (
          <g key={item.day}>
            <rect
              x={x}
              y={y}
              width={barW}
              height={Math.max(2, barH)}
              rx={4}
              fill="#059669"
            >
              <title>{`${item.day}: ${item.count}`}</title>
            </rect>
            <text
              x={x + barW / 2}
              y={height - 6}
              textAnchor="middle"
              fill="var(--muted)"
              fontSize="9"
            >
              {item.day.slice(5)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
