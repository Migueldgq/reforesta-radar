// Run with `npm test` (node --test, TZ=Europe/Madrid). Plain Node strips the types, hence the ".ts" import.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import type { SourceHealth } from "@/lib/types";
import { failingLabel, failingSentence, failingSources, freshnessLabel, sourceState } from "./source-health.ts";

function src(id: string, status: SourceHealth["status"], name = id.toUpperCase(), count = 3): SourceHealth {
  return { id, name, category: "Boletín Oficial", status, count, url: "", note: "" };
}

describe("sourceState and failingSources", () => {
  test("ok is not failing", () => {
    assert.equal(sourceState(src("bdns", "ok")), "ok");
    assert.deepEqual(failingSources([src("bdns", "ok")]), []);
  });

  test("ok with no calls is 'empty', not failing", () => {
    assert.equal(sourceState(src("bdns", "ok", "BDNS", 0)), "empty");
    assert.deepEqual(failingSources([src("bdns", "ok", "BDNS", 0)]), []);
  });

  test("error is failing", () => {
    const bocm = src("bocm", "error");
    assert.equal(sourceState(bocm), "error");
    assert.deepEqual(failingSources([bocm]), [bocm]);
  });

  test("disabled is switched off by configuration, not failing", () => {
    assert.equal(sourceState(src("dog", "disabled")), "disabled");
    assert.deepEqual(failingSources([src("dog", "disabled")]), []);
  });

  test("a partial rsc list is due for a review, not failing", () => {
    assert.equal(sourceState(src("rsc", "partial")), "review");
    assert.deepEqual(failingSources([src("rsc", "partial")]), []);
  });

  test("any other partial source is failing", () => {
    const boe = src("boe", "partial");
    assert.equal(sourceState(boe), "partial");
    assert.deepEqual(failingSources([boe]), [boe]);
  });

  test("keeps only the failing ones, in order", () => {
    const all = [src("bdns", "ok"), src("bocm", "error"), src("dog", "disabled"), src("rsc", "partial"), src("eu", "partial")];
    assert.deepEqual(
      failingSources(all).map((s) => s.id),
      ["bocm", "eu"],
    );
  });
});

describe("header text", () => {
  const now = new Date("2026-12-27T15:00:00+01:00");
  const today = "2026-12-27T08:02:00.000Z"; // 9:02 in Madrid

  test("plural of the count", () => {
    assert.equal(failingLabel(1), "1 fuente con fallo");
    assert.equal(failingLabel(2), "2 fuentes con fallo");
  });

  test("no failing source: only the freshness", () => {
    assert.equal(freshnessLabel(today, [src("bdns", "ok"), src("rsc", "partial")], now), "Datos de hoy, 9:02");
  });

  test("one failing source", () => {
    assert.equal(freshnessLabel(today, [src("bdns", "ok"), src("bocm", "error")], now), "Datos de hoy, 9:02 · 1 fuente con fallo");
  });

  test("two failing sources", () => {
    const sources = [src("bocm", "error"), src("boe", "partial"), src("dog", "disabled")];
    assert.equal(freshnessLabel(today, sources, now), "Datos de hoy, 9:02 · 2 fuentes con fallo");
  });

  test("yesterday's data keeps the count", () => {
    assert.equal(freshnessLabel("2026-12-26T08:02:00.000Z", [src("bocm", "error")], now), "Datos de ayer, 9:02 · 1 fuente con fallo");
  });
});

describe("failingSentence", () => {
  test("names one source by its short name", () => {
    assert.equal(
      failingSentence([src("bocm", "error", "BOCM · Comunidad de Madrid")]),
      "BOCM falló en la última carga: puede faltar alguna de sus convocatorias.",
    );
  });

  test("names several with a Spanish list", () => {
    const failing = [src("bocm", "error", "BOCM · Comunidad de Madrid"), src("boe", "partial", "BOE"), src("dog", "error", "DOG · Diario Oficial de Galicia")];
    assert.equal(failingSentence(failing), "BOCM, BOE y DOG fallaron en la última carga: puede faltar alguna de sus convocatorias.");
  });
});
