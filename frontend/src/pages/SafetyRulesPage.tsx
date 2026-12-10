import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { equipmentLabel, json, request } from "../api";
import { Message } from "../components/Common";
import type {
  Rule,
  SafetyProfileEntry,
  SeverityLevel,
  ToastMessage,
  Translate,
} from "../types";

const EQUIPMENTS = ["helmet", "vest", "boots", "goggles", "gloves"] as const;
const SEVERITIES: SeverityLevel[] = ["INFO", "WARNING", "CRITICAL"];

export function SafetyRulesPage({
  t,
  pushToast,
}: {
  t: Translate;
  pushToast: (toast: Omit<ToastMessage, "id">) => void;
}) {
  const cache = useQueryClient();
  const [selectedProfile, setSelectedProfile] = useState("");
  const [newProfileName, setNewProfileName] = useState("");
  const [newProfileDesc, setNewProfileDesc] = useState("");

  const values = useQuery({
    queryKey: ["rules"],
    queryFn: () => request<Rule>("/safety-rules"),
  });

  const profiles = useQuery({
    queryKey: ["profiles"],
    queryFn: () =>
      request<Record<string, SafetyProfileEntry>>("/safety-rules/profiles"),
  });

  const save = useMutation({
    mutationFn: (rule: Rule) => request("/safety-rules", json("PATCH", rule)),
    onSuccess: () => {
      void cache.invalidateQueries({ queryKey: ["rules"] });
      pushToast({
        severity: "INFO",
        title: t("Règles enregistrées", "Rules saved"),
      });
    },
  });

  const createProfile = useMutation({
    mutationFn: (payload: {
      name: string;
      description: string;
      config: Rule;
    }) => request("/safety-rules/profiles", json("POST", payload)),
    onSuccess: () => {
      setNewProfileName("");
      setNewProfileDesc("");
      void cache.invalidateQueries({ queryKey: ["profiles"] });
      pushToast({
        severity: "INFO",
        title: t("Profil personnalisé créé", "Custom profile created"),
      });
    },
  });

  const deleteProfile = useMutation({
    mutationFn: (id: string) =>
      request(`/safety-rules/profiles/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedProfile("");
      void cache.invalidateQueries({ queryKey: ["profiles"] });
    },
  });

  const activeData: Rule | undefined =
    (selectedProfile ? profiles.data?.[selectedProfile] : undefined) ??
    values.data;

  function extractFormRule(form: HTMLFormElement): Rule {
    const fields = new FormData(form);
    const severity: Record<string, SeverityLevel> = {};
    for (const eq of EQUIPMENTS) {
      severity[eq] = (String(fields.get(`sev_${eq}`)) ||
        "WARNING") as SeverityLevel;
    }
    return {
      required: fields.getAll("equipment").map(String),
      threshold: Number(fields.get("threshold")),
      confirmation_seconds: Number(fields.get("confirmation")),
      cooldown_seconds: Number(fields.get("cooldown")),
      severity,
    };
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(extractFormRule(event.currentTarget));
  }

  const customProfiles = Object.values(profiles.data ?? {}).filter(
    (p) => !p.builtin && p.id,
  );

  return (
    <>
      <section className="panel">
        {(values.error ||
          save.error ||
          createProfile.error ||
          deleteProfile.error) && (
          <Message error>
            {values.error?.message ??
              save.error?.message ??
              createProfile.error?.message ??
              deleteProfile.error?.message}
          </Message>
        )}

        <div className="toolbar">
          <label>
            {t("Profil de départ", "Starting profile")}
            <select
              value={selectedProfile}
              onChange={(event) => setSelectedProfile(event.target.value)}
            >
              <option value="">{t("Règle active enregistrée", "Active saved rule")}</option>
              {Object.entries(profiles.data ?? {}).map(([key, item]) => (
                <option key={key} value={key}>
                  {item.label} {item.builtin ? "" : `(${t("Personnalisé", "Custom")})`}
                </option>
              ))}
            </select>
          </label>
        </div>

        <p className="muted note">
          {t(
            "Les profils de sécurité sont des configurations techniques personnalisables et ne constituent pas des normes réglementaires certifiées.",
            "Safety profiles are customizable technical configurations and do not represent certified regulatory standards.",
          )}
        </p>

        {activeData && (
          <form
            key={selectedProfile || "saved"}
            className="form top-gap"
            onSubmit={onSubmit}
          >
            <fieldset>
              <legend>
                {t("Équipements obligatoires & sévérité", "Required PPE & severity")}
              </legend>
              {EQUIPMENTS.map((eq) => (
                <div className="rule-row" key={eq}>
                  <label className="check">
                    <input
                      type="checkbox"
                      name="equipment"
                      value={eq}
                      defaultChecked={activeData.required.includes(eq)}
                    />
                    {equipmentLabel(eq, t)}
                  </label>
                  <select
                    name={`sev_${eq}`}
                    aria-label={`${eq} severity`}
                    defaultValue={activeData.severity?.[eq] ?? "WARNING"}
                  >
                    {SEVERITIES.map((lvl) => (
                      <option key={lvl} value={lvl}>
                        {lvl}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </fieldset>

            <div className="controls-grid">
              <label>
                {t("Seuil de confiance", "Confidence threshold")}
                <input
                  type="number"
                  required
                  name="threshold"
                  min="0.15"
                  max="1"
                  step="0.01"
                  defaultValue={activeData.threshold}
                />
              </label>
              <label>
                {t("Confirmation (secondes)", "Confirmation (seconds)")}
                <input
                  type="number"
                  required
                  name="confirmation"
                  min="0"
                  max="60"
                  step="0.5"
                  defaultValue={activeData.confirmation_seconds}
                />
              </label>
              <label>
                {t("Cooldown des alertes (s)", "Alert cooldown (s)")}
                <input
                  type="number"
                  required
                  name="cooldown"
                  min="0"
                  max="300"
                  step="1"
                  defaultValue={activeData.cooldown_seconds ?? 10}
                />
              </label>
            </div>

            <div className="toolbar">
              <button disabled={save.isPending}>
                {t("Appliquer comme règle active", "Apply as active rule")}
              </button>
              {save.isSuccess && (
                <span role="status" className="muted">
                  {t("Règles enregistrées", "Rules saved")}
                </span>
              )}
            </div>
          </form>
        )}
      </section>

      <section className="panel">
        <h2>{t("Profils personnalisés", "Custom profiles")}</h2>
        <form
          className="toolbar"
          onSubmit={(e) => {
            e.preventDefault();
            if (!newProfileName.trim() || !values.data) return;
            createProfile.mutate({
              name: newProfileName.trim(),
              description: newProfileDesc.trim(),
              config: values.data,
            });
          }}
        >
          <input
            type="text"
            required
            minLength={2}
            maxLength={80}
            placeholder={t("Nom du profil (ex: Zone Grue)", "Profile name")}
            value={newProfileName}
            onChange={(e) => setNewProfileName(e.target.value)}
          />
          <input
            type="text"
            maxLength={400}
            placeholder={t("Description (optionnelle)", "Description (optional)")}
            value={newProfileDesc}
            onChange={(e) => setNewProfileDesc(e.target.value)}
          />
          <button disabled={createProfile.isPending || !values.data}>
            <Plus size={15} />{" "}
            {t("Sauvegarder la règle active en profil", "Save active rule as profile")}
          </button>
        </form>

        <div className="top-gap">
          {customProfiles.length === 0 ? (
            <div className="empty">
              {t("Aucun profil personnalisé", "No custom profiles yet")}
            </div>
          ) : (
            customProfiles.map((item) => (
              <div className="row" key={item.id}>
                <div>
                  <strong>{item.label}</strong>
                  <small className="block">
                    {item.description || item.required.join(", ")} ·{" "}
                    {t("Seuil", "Threshold")} {Math.round(item.threshold * 100)}%
                  </small>
                </div>
                <button
                  className="secondary"
                  disabled={deleteProfile.isPending}
                  onClick={() => item.id && deleteProfile.mutate(item.id)}
                  aria-label={t("Supprimer", "Delete")}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))
          )}
        </div>
      </section>
    </>
  );
}
