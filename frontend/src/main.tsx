import {
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  Activity,
  Bell,
  Camera,
  ChartNoAxesCombined,
  CheckCheck,
  FlaskConical,
  History,
  Image,
  Settings,
  ShieldCheck,
  Video,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { enableAudio, request, settingsKey, soundKey, voiceKey } from "./api";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ImageAnalysisPage } from "./pages/ImageAnalysisPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { LiveDetectionPage } from "./pages/LiveDetectionPage";
import { ModelLabPage } from "./pages/ModelLabPage";
import { OverviewPage } from "./pages/OverviewPage";
import { SafetyRulesPage } from "./pages/SafetyRulesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { VideoAnalysisPage } from "./pages/VideoAnalysisPage";
import "./style.css";
import type {
  Health,
  NotificationsResponse,
  Overview,
  ToastMessage,
  Translate,
} from "./types";

const navigation = [
  ["/", "Vue d’ensemble", "Overview", Activity],
  ["/live", "Détection en direct", "Live Detection", Camera],
  ["/videos", "Analyse vidéo", "Video Analysis", Video],
  ["/images", "Analyse d’image", "Image Analysis", Image],
  ["/history", "Historique", "History", History],
  ["/incidents", "Incidents", "Incidents", Bell],
  ["/analytics", "Statistiques", "Analytics", ChartNoAxesCombined],
  ["/models", "Laboratoire IA", "Model Lab", FlaskConical],
  ["/rules", "Règles de sécurité", "Safety Rules", ShieldCheck],
  ["/settings", "Paramètres", "Settings", Settings],
] as const;

const queryClient = new QueryClient();

function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const cache = useQueryClient();

  const [language, setLanguage] = useState(
    localStorage.getItem(settingsKey + ":lang") === "en" ? "en" : "fr",
  );
  const [theme, setTheme] = useState(
    localStorage.getItem(settingsKey + ":theme") ?? "system",
  );
  const [sound, setSound] = useState(Boolean(localStorage.getItem(soundKey)));
  const [voice, setVoice] = useState(Boolean(localStorage.getItem(voiceKey)));
  const [notifOpen, setNotifOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const pushToast = useCallback((toast: Omit<ToastMessage, "id">) => {
    const id = `${Date.now()}-${Math.random()}`;
    setToasts((prev) => [{ ...toast, id }, ...prev.slice(0, 3)]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 5500);
  }, []);

  const dashboard = useQuery({
    queryKey: ["overview"],
    queryFn: () => request<Overview>("/analytics/overview"),
    refetchInterval: 5000,
  });

  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => request<Health>("/health"),
    refetchInterval: 5000,
  });

  const notifications = useQuery({
    queryKey: ["notifications"],
    queryFn: () => request<NotificationsResponse>("/notifications?limit=25"),
    refetchInterval: 5000,
  });

  const markRead = useMutation({
    mutationFn: (id: string) =>
      request(`/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () =>
      void cache.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAllRead = useMutation({
    mutationFn: () => request("/notifications/read-all", { method: "POST" }),
    onSuccess: () =>
      void cache.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const t: Translate = (fr, en) => (language === "fr" ? fr : en);
  const title = navigation.find(([path]) => path === location.pathname);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.lang = language;
    localStorage.setItem(settingsKey + ":lang", language);
    localStorage.setItem(settingsKey + ":theme", theme);
  }, [language, theme]);

  function onToggleSound(enabled: boolean) {
    setSound(enabled);
    if (enabled) {
      localStorage.setItem(soundKey, "on");
      enableAudio();
    } else {
      localStorage.removeItem(soundKey);
    }
  }

  function onToggleVoice(enabled: boolean) {
    setVoice(enabled);
    if (enabled) {
      localStorage.setItem(voiceKey, "on");
    } else {
      localStorage.removeItem(voiceKey);
    }
  }

  const unreadCount = notifications.data?.unread_count ?? 0;

  return (
    <div className="shell">
      <aside>
        <NavLink className="brand" to="/">
          <img src="/shield.svg" alt="" />
          <div>
            <span>SafeWork AI</span>
            <small className="brand-sub">Intelligent Vision</small>
          </div>
        </NavLink>
        <nav>
          {navigation.map(([path, fr, en, Icon]) => (
            <NavLink key={path} to={path} end>
              <Icon size={18} />
              <span>{t(fr, en)}</span>
              {path === "/incidents" && (dashboard.data?.open_incidents ?? 0) > 0 && (
                <span className="nav-badge">{dashboard.data!.open_incidents}</span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="aside-foot">
          {t("Exécution 100 % locale", "100% local execution")}
        </div>
      </aside>

      <main>
        <header>
          <span className="breadcrumb">
            {t("SafeWork AI", "SafeWork AI")} /{" "}
            <strong>{title ? t(title[1], title[2]) : ""}</strong>
          </span>

          <div className="header-actions">
            <span className="pill">
              <i className={health.data?.weights_available ? "online" : ""} />
              {health.data?.weights_available
                ? `${health.data.model} · ${(health.data.device ?? "cpu").toUpperCase()}`
                : t("Modèle indisponible", "Model unavailable")}
            </span>

            <div className="notif-anchor">
              <button
                type="button"
                className="secondary icon-btn"
                aria-label={t("Centre de notifications", "Notification center")}
                onClick={() => setNotifOpen((prev) => !prev)}
              >
                <Bell size={16} />
                {unreadCount > 0 && (
                  <span className="notif-count">{unreadCount}</span>
                )}
              </button>

              {notifOpen && (
                <div className="notif-popover panel">
                  <div className="panel-head">
                    <strong>{t("Notifications", "Notifications")}</strong>
                    <div className="toolbar">
                      {unreadCount > 0 && (
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => markAllRead.mutate()}
                        >
                          <CheckCheck size={14} /> {t("Tout lire", "Read all")}
                        </button>
                      )}
                      <button
                        type="button"
                        className="secondary"
                        onClick={() => setNotifOpen(false)}
                      >
                        <X size={14} />
                      </button>
                    </div>
                  </div>
                  <div className="notif-list">
                    {!notifications.data?.items.length ? (
                      <div className="empty">
                        {t("Aucune notification", "No notifications")}
                      </div>
                    ) : (
                      notifications.data.items.map((item) => (
                        <div
                          key={item.id}
                          className={`notif-item ${item.read ? "read" : "unread"}`}
                          onClick={() => {
                            if (!item.read) markRead.mutate(item.id);
                            if (item.incident_id) {
                              setNotifOpen(false);
                              navigate("/incidents");
                            }
                          }}
                        >
                          <div className="notif-title">
                            <strong>{item.title}</strong>
                            <small>
                              {new Date(item.created_at).toLocaleTimeString()}
                            </small>
                          </div>
                          <p>{item.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <select
              aria-label={t("Langue", "Language")}
              value={language}
              onChange={(e) =>
                setLanguage(e.target.value === "en" ? "en" : "fr")
              }
            >
              <option value="fr">FR</option>
              <option value="en">EN</option>
            </select>

            <select
              aria-label={t("Thème", "Theme")}
              value={theme}
              onChange={(e) => setTheme(e.target.value)}
            >
              <option value="system">{t("Système", "System")}</option>
              <option value="light">{t("Clair", "Light")}</option>
              <option value="dark">{t("Sombre", "Dark")}</option>
            </select>
          </div>
        </header>

        <div className="workspace">
          <h1>
            {title
              ? t(title[1], title[2])
              : t("Page introuvable", "Page not found")}
          </h1>

          <Routes>
            <Route
              path="/"
              element={<OverviewPage t={t} health={health.data} />}
            />
            <Route path="/analytics" element={<AnalyticsPage t={t} />} />
            <Route
              path="/history"
              element={<HistoryPage t={t} language={language} />}
            />
            <Route
              path="/images"
              element={<ImageAnalysisPage t={t} language={language} />}
            />
            <Route
              path="/videos"
              element={
                <VideoAnalysisPage
                  t={t}
                  language={language}
                  pushToast={pushToast}
                />
              }
            />
            <Route
              path="/live"
              element={
                <LiveDetectionPage
                  t={t}
                  language={language}
                  pushToast={pushToast}
                />
              }
            />
            <Route
              path="/incidents"
              element={<IncidentsPage t={t} language={language} />}
            />
            <Route
              path="/rules"
              element={<SafetyRulesPage t={t} pushToast={pushToast} />}
            />
            <Route
              path="/models"
              element={<ModelLabPage t={t} pushToast={pushToast} />}
            />
            <Route
              path="/settings"
              element={
                <SettingsPage
                  t={t}
                  language={language}
                  setLanguage={setLanguage}
                  theme={theme}
                  setTheme={setTheme}
                  sound={sound}
                  onToggleSound={onToggleSound}
                  voice={voice}
                  onToggleVoice={onToggleVoice}
                  health={health.data}
                />
              }
            />
          </Routes>
        </div>
      </main>

      {toasts.length > 0 && (
        <div className="toast-stack" role="region" aria-live="polite">
          {toasts.map((toast) => (
            <div
              key={toast.id}
              className={`toast ${toast.severity.toLowerCase()}`}
            >
              <div>
                <strong>{toast.title}</strong>
                {toast.detail && <small className="block">{toast.detail}</small>}
              </div>
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  setToasts((prev) => prev.filter((t) => t.id !== toast.id))
                }
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);
