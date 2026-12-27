// Only type imports here: the unit tests run this file with plain `node --test`, which cannot resolve the "@/" alias.
import type { SourceHealth } from "@/lib/types";

/**
 * What a source's last load means for the team. Fuentes draws its badge from this, and Inicio and the sidebar
 * count the failing ones with `failingSources`, so the screens can never disagree (ADR 0046).
 */
export type SourceState = "error" | "partial" | "review" | "disabled" | "empty" | "ok";

export function sourceState(s: SourceHealth): SourceState {
  if (s.status === "error") return "error";
  // Switched off by configuration (ADR 0034): not a failure.
  if (s.status === "disabled") return "disabled";
  // The company programmes are a hand-made list: "partial" there means it is due for a review (ADR 0031).
  if (s.status === "partial" && s.id === "rsc") return "review";
  // Any other "partial" lost data: some searches or days failed, or the last run failed and the API serves the
  // rows of the last one that worked (backend/app/api/state.py, read_sources).
  if (s.status === "partial") return "partial";
  return s.count === 0 ? "empty" : "ok";
}

/** Sources whose last load failed in whole or in part: some of their calls may be missing. */
export function failingSources(sources: SourceHealth[]): SourceHealth[] {
  return sources.filter((s) => {
    const state = sourceState(s);
    return state === "error" || state === "partial";
  });
}

/** "1 fuente con fallo" / "2 fuentes con fallo". */
export function failingLabel(n: number): string {
  return n === 1 ? "1 fuente con fallo" : `${n} fuentes con fallo`;
}

/** "BOCM · Comunidad de Madrid" → "BOCM": the short name, for a sentence. */
export function shortSourceName(s: SourceHealth): string {
  return s.name.split(" · ")[0];
}

/** "BOCM falló en la última carga: …" / "BOCM y DOG fallaron …": true for a whole failure and for a partial one. */
export function failingSentence(failing: SourceHealth[]): string {
  const names = new Intl.ListFormat("es-ES", { type: "conjunction" }).format(failing.map(shortSourceName));
  const verb = failing.length === 1 ? "falló" : "fallaron";
  return `${names} ${verb} en la última carga: puede faltar alguna de sus convocatorias.`;
}

/** "Datos de hoy, 9:02" / "Datos de ayer, 9:02" / "Datos del 12 nov" (local time). */
export function fmtFreshness(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const days = Math.round(
    (new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() -
      new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) /
      86_400_000,
  );
  const time = d.toLocaleTimeString("es-ES", { hour: "numeric", minute: "2-digit" });
  if (days <= 0) return `Datos de hoy, ${time}`;
  if (days === 1) return `Datos de ayer, ${time}`;
  return `Datos del ${d.toLocaleDateString("es-ES", { day: "numeric", month: "short" }).replace(".", "")}`;
}

/** The sidebar's freshness line: "Datos de hoy, 9:02 · 1 fuente con fallo" when some source failed. */
export function freshnessLabel(iso: string, sources: SourceHealth[], now = new Date()): string {
  const n = failingSources(sources).length;
  const when = fmtFreshness(iso, now);
  return n > 0 ? `${when} · ${failingLabel(n)}` : when;
}
