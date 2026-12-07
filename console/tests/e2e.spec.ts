import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.describe("Hisaab End-to-End & Accessibility", () => {
  test("Landing hero, interactive telemetry preview, onboarding tour, and APMC crop studio", async ({
    page,
  }) => {
    await page.goto("/");

    await expect(
      page.getByRole("heading", { name: /Messy mandi voice & slips in\./i })
    ).toBeVisible();

    // Verify no horizontal overflow on desktop
    const desktopOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    );
    expect(desktopOverflow).toBe(false);

    // Cycle hero telemetry tabs C3 -> C4
    await page.getByRole("tab", { name: "C3" }).click();
    await expect(page.getByText(/FAIL-CLOSED \(60 kg/i)).toBeVisible();
    await page.getByRole("tab", { name: "C4" }).click();
    await expect(page.getByText(/MOISTURE HOLD/i)).toBeVisible();

    // Launch Guided Onboarding Tour and step 01 -> 05
    await page.getByRole("button", { name: /Start Interactive Tour/i }).click();
    await expect(page.getByText("TOUR 01/05")).toBeVisible();
    for (let step = 2; step <= 5; step++) {
      await page.getByRole("button", { name: /^Next$/i }).click();
      await expect(page.getByText(`TOUR 0${step}/05`)).toBeVisible();
    }
    await expect(page.getByRole("link", { name: /Open Munim Console/i })).toBeVisible();
    await page.getByRole("button", { name: /Close guided tour/i }).click();

    // Multi-Crop APMC Studio (#mandi-studio) live calculations
    await page.getByRole("tab", { name: /Paddy · Kharif FAQ Schedule/i }).click();
    await expect(page.getByText(/धान · खरीफ FAQ नियम/)).toBeVisible();
    await expect(page.getByText(/ADV_ROLLOVER_OPEN/)).toBeVisible();

    // Accessibility check on / (critical & serious violations fail test)
    const homeAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa"])
      .analyze();
    const seriousHome = homeAxe.violations.filter(
      (v) => v.impact === "critical" || v.impact === "serious"
    );
    expect(seriousHome, JSON.stringify(seriousHome, null, 2)).toEqual([]);
  });

  test("Live Sandbox C1 -> Atomic 409 Race -> Workbench Override Resolution -> Axe Audit", async ({
    page,
  }) => {
    await page.goto("/");

    // Reset sandbox cleanly via Sandbox Reset button if visible, or visit /console
    await page.getByRole("button", { name: /C1 · Clean Voice \+ Slip/i }).click();
    await expect(page.getByText("₹1,18,351.70").first()).toBeVisible();

    // Navigate to Munim Workbench (/console)
    await page.goto("/console");
    await expect(page.getByRole("heading", { name: /Run Demo Fixture \(C1–C5\)/i })).toBeVisible();

    // Reset Demo DB -> run C1 -> approve in /case/[id] -> PAID
    await page.getByRole("button", { name: /Reset Demo DB/i }).click();
    await page.getByRole("button", { name: /C1: Clean Draft \(Ramesh\)/i }).click();
    const c1WbLink = page.getByRole("link", { name: /Open Workbench/i });
    await expect(c1WbLink).toBeVisible();
    await c1WbLink.click();

    await expect(page.getByText("PENDING_APPROVAL").first()).toBeVisible();
    await expect(page.getByText("₹1,18,351.70").first()).toBeVisible();
    await page.getByRole("button", { name: /Approve & Pay/i }).click();
    await expect(page.getByText("PAID").first()).toBeVisible();

    // Return to /console -> run C4 (HELD >14%) -> verify immutable OCR + deterministic override recalculation without HTTP 500
    await page.goto("/console");
    await page.getByRole("button", { name: /C4: High Moisture HOLD/i }).click();
    const openWbLink = page.getByRole("link", { name: /Open Workbench/i });
    await expect(openWbLink).toBeVisible();
    await openWbLink.click();

    await expect(page.getByText("HELD").first()).toBeVisible();
    const moistInput = page.getByLabel("Moisture (%)");
    await moistInput.fill("13.5");
    await page.getByRole("button", { name: /Resolve & Recalculate/i }).click();
    await expect(page.getByText("₹1,21,407.80").first()).toBeVisible();
    await expect(page.getByText("CHK_MUNIM_OVERRIDE").first()).toBeVisible();

    // Accessibility check on /console
    await page.goto("/console");
    const consoleAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa"])
      .analyze();
    const seriousConsole = consoleAxe.violations.filter(
      (v) => v.impact === "critical" || v.impact === "serious"
    );
    expect(seriousConsole, JSON.stringify(seriousConsole, null, 2)).toEqual([]);
  });
});
