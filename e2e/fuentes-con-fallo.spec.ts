import type { Page } from "@playwright/test";
import { expect, expectNoCrash, test } from "./fixtures";

/**
 * A source that failed in the last load is visible on Inicio and in the sidebar, not only in Fuentes (ADR 0046).
 * Member `miembro`, read-only. The seed only writes runs that went well, so the failure is put into the API's answer
 * here: BDNS becomes "error" and a disabled source is added, which must not count. How the API turns a failed run
 * into that status is tested in backend/tests/test_store.py.
 */

const alert = (page: Page) => page.getByRole("status").filter({ hasText: "en la última carga" });
const freshness = (page: Page) => page.getByTestId("frescura");

async function failBdns(page: Page) {
  await page.route("**/api/oportunidades*", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.sources = [
      ...body.sources.map((s: { id: string }) => (s.id === "bdns" ? { ...s, status: "error", count: 0, note: "Sin respuesta en 480 s" } : s)),
      { id: "dog", name: "DOG · Diario Oficial de Galicia", category: "Boletín Oficial", status: "disabled", count: 0, url: "", note: "" },
    ];
    await route.fulfill({ response, json: body });
  });
}

test("with every source ok, Inicio warns of nothing", async ({ as }) => {
  const page = await as("miembro");
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Convocatorias", level: 1 })).toBeVisible();
  await expect(freshness(page)).toHaveText(/^Datos de hoy, \d{1,2}:\d{2}$/);
  await expect(alert(page)).toHaveCount(0);
});

test("one source with an error: Inicio names it and the sidebar counts it", async ({ as }) => {
  const page = await as("miembro");
  await failBdns(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Convocatorias", level: 1 })).toBeVisible();

  await expect(alert(page)).toContainText("1 fuente con fallo");
  await expect(alert(page)).toContainText("BDNS falló en la última carga: puede faltar alguna de sus convocatorias.");
  await expect(freshness(page)).toHaveText(/^Datos de hoy, \d{1,2}:\d{2} · 1 fuente con fallo$/);

  // Fuentes says the same thing about the same source
  await alert(page).getByRole("link", { name: "Ver Fuentes" }).click();
  await expect(page.getByRole("heading", { name: "Fuentes", level: 1 })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: "BDNS" })).toContainText("Error");
  await expect(page.getByRole("row").filter({ hasText: "DOG" })).toContainText("Desactivada");
  await expectNoCrash(page);
});
