import { expect, test } from "playwright/test";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const testMarker = "greeninvest-browser-test-page-initialized";
    if (window.name !== testMarker) {
      window.localStorage.clear();
      window.sessionStorage.clear();
      window.name = testMarker;
    }
  });
});

test("homepage clearly offers both consumer journeys", async ({ page }) => {
  let impactSummaryRequests = 0;
  await page.route("**/api/impact/summary", async (route) => {
    impactSummaryRequests += 1;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        enabled: true,
        available: true,
        scope: "central",
        provider: "test",
        schema_version: 1,
        message: "Aggregate impact is available.",
        updated_at: "2026-08-14T00:00:00Z",
        minimum_feedback_sample: 20,
        totals: {
          completed_analyses: 84,
          anonymous_sessions: 71,
          cities_represented: 9,
          quotation_analyses: 18,
          system_value_pkr: 2400000,
          solar_sizes_evaluated: 760,
          battery_sizes_evaluated: 390,
          configurations_evaluated: 3420,
          selected_solar_kw: 512,
          selected_battery_kwh: 220,
          battery_backed_plans: 31,
          feedback_responses: 24,
        },
        distributions: {
          verdicts: [
            { label: "INSTALL", value: 50 },
            { label: "CONDITIONAL", value: 24 },
            { label: "DO NOT INSTALL", value: 10 },
          ],
          customer_segments: [
            { label: "Residential", value: 60 },
            { label: "Commercial / institutional", value: 24 },
          ],
          cities: [
            { label: "Lahore", value: 36 },
            { label: "Karachi", value: 28 },
            { label: "Rawalpindi/Islamabad", value: 20 },
          ],
          solar_capacity_bands: [
            { label: "No solar", value: 4 },
            { label: "Under 5 kW", value: 20 },
            { label: "5-10 kW", value: 40 },
            { label: "Above 10 kW", value: 20 },
          ],
          battery_capacity_bands: [
            { label: "No battery", value: 53 },
            { label: "Under 5 kWh", value: 10 },
            { label: "5-10 kWh", value: 16 },
            { label: "Above 10 kWh", value: 5 },
          ],
        },
        feedback: {
          usefulness: [
            { label: "yes", value: 12 },
            { label: "partly", value: 8 },
            { label: "no", value: 4 },
          ],
          considering_solar: [
            { label: "yes", value: 10 },
            { label: "exploring", value: 11 },
            { label: "no", value: 3 },
          ],
          improved_understanding: [
            { label: "yes", value: 16 },
            { label: "partly", value: 6 },
            { label: "no", value: 2 },
          ],
          different_system_intent: [
            { label: "yes", value: 9 },
            { label: "maybe", value: 10 },
            { label: "no", value: 5 },
          ],
        },
        impact_statement: null,
      }),
    });
  });
  await page.goto("/");

  await expect(
    page.getByRole("heading", { name: /A better\s*energy\s*decision/ })
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /What’s the right\s*system for me/ })
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: /Is this quote\s*worth considering/ })
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Your final utility bill may include more." })
  ).toBeVisible();

  const recommend = page.locator('a[href="/calculator/?mode=recommend"]').filter({
    hasText: "Build my recommendation"
  });
  const quote = page.locator('a[href="/calculator/?mode=quote"]').filter({
    hasText: "Check my installer quote"
  });
  await expect(recommend).toHaveCount(1);
  await expect(quote).toHaveCount(1);

  const impactSnapshot = page.getByRole("region", { name: "What GreenInvest has assessed." });
  await expect(impactSnapshot.getByText("PKR 0")).toHaveCount(0);
  await expect(impactSnapshot.locator('[aria-label="Loading"]')).toHaveCount(4);
  expect(impactSummaryRequests).toBe(0);
  await impactSnapshot.scrollIntoViewIfNeeded();
  await expect(impactSnapshot.getByText("PKR 2.40m")).toBeVisible();
  await expect(impactSnapshot.getByLabel("3,420")).toBeVisible();
  await expect(impactSnapshot.getByLabel("760")).toBeVisible();
  await expect(impactSnapshot.getByLabel("390")).toBeVisible();
  expect(await impactSnapshot.locator(".home-impact-metric small").first().evaluate(
    (element) => Number.parseFloat(getComputedStyle(element).fontSize),
  )).toBeGreaterThanOrEqual(13);
  await expect(impactSnapshot.getByText("Completed analyses", { exact: true })).toHaveCount(0);
  await expect(impactSnapshot.getByRole("link", { name: /See detailed impact/ })).toHaveAttribute("href", "/impact/");
  expect(impactSummaryRequests).toBe(1);
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("greeninvest:impact-updated")));
  await expect.poll(() => impactSummaryRequests).toBe(2);

  await impactSnapshot.getByRole("link", { name: /See detailed impact/ }).click();
  await expect(page.getByRole("heading", { name: /What GreenInvest/ })).toBeVisible();
  await expect(page.getByText("Completed analyses", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Configurations fully evaluated")).toBeVisible();
  await expect(page.getByText("3,420", { exact: true })).toBeVisible();
  await expect(page.getByText("Solar sizes evaluated")).toBeVisible();
  await expect(page.getByText("760", { exact: true })).toBeVisible();
  await expect(page.getByText("Battery sizes evaluated")).toBeVisible();
  await expect(page.getByText("390", { exact: true })).toBeVisible();
  expect(await page.locator(".impact-kpi small").first().evaluate(
    (element) => Number.parseFloat(getComputedStyle(element).fontSize),
  )).toBeGreaterThanOrEqual(13);
  expect(await page.locator(".impact-kpi p").first().evaluate(
    (element) => Number.parseFloat(getComputedStyle(element).fontSize),
  )).toBeGreaterThanOrEqual(14);
  await expect(page.getByRole("img", { name: "Needs review: 28.6 percent" }).locator("b")).toHaveText("28.6%");
  await expect(page.getByRole("img", { name: "Install: 59.5 percent" }).locator("b")).toHaveText("59.5%");
  await expect(page.getByRole("img", { name: "Do not install: 11.9 percent" }).locator("b")).toHaveText("11.9%");
  await expect(page.getByRole("img", { name: "Yes: 50 percent" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Partly: 33 percent" })).toBeVisible();
  await expect(page.getByRole("img", { name: "No: 17 percent" })).toBeVisible();
  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.locator(".impact-nav").evaluate((header) =>
      header.getBoundingClientRect().bottom <= document.querySelector(".impact-hero").getBoundingClientRect().top + 1
    )).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  }
});

test("a completed anonymous calculation retries without optional feedback", async ({ page }) => {
  let analysisRequests = 0;
  let feedbackRequests = 0;
  await page.route("**/api/impact/analyses", async (route) => {
    analysisRequests += 1;
    await route.fulfill({
      status: 202,
      contentType: "application/json",
      body: JSON.stringify({
        enabled: true,
        available: true,
        scope: "central project store",
        schema_version: 1,
        message: "Anonymous analysis activity reached the central project store.",
        recorded: true,
        owner_received: true,
        delivery: "central",
      }),
    });
  });
  await page.route("**/api/impact/feedback", async (route) => {
    feedbackRequests += 1;
    await route.abort();
  });

  await page.goto("/");
  await page.evaluate(() => {
    window.localStorage.setItem("greeninvest-impact-pending-v1", JSON.stringify([{
      analysis_id: "offline-analysis-1",
      session_id: "offline-session-1",
      city: "Lahore",
      customer_type: "Household",
      journey: "recommend",
      verdict: "INSTALL",
      selected_solar_kw: 6,
      selected_battery_kwh: 5,
      system_value_pkr: 1300000,
      solar_sizes_evaluated: 20,
      battery_sizes_evaluated: 8,
      configurations_evaluated: 160,
    }]));
  });
  await page.reload();

  await expect.poll(() => analysisRequests).toBe(1);
  await expect.poll(() => page.evaluate(() => (
    window.localStorage.getItem("greeninvest-impact-pending-v1")
  ))).toBeNull();
  expect(feedbackRequests).toBe(0);
});

test("guided recommendation keeps constraints visible and returns evidence", async ({
  page
}) => {
  // Shared CI runners can be slower, so allow the full production service ceiling.
  test.setTimeout(330_000);
  const advancedRequests = [];
  await page.route("**/api/analysis/sensitivity", async (route) => {
    advancedRequests.push("sensitivity");
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      rows: [{ Driver: "Grid tariff", "Input unit": "PKR/kWh", "Base input": 47.69, "Lower input": 38.152, "Upper input": 57.228, "Lower multiplier": 0.8, "Upper multiplier": 1.2, "Lower-case NPV": 800000, "Base NPV": 1100000, "Upper-case NPV": 1450000, "Lower NPV change": -300000, "Upper NPV change": 350000, "NPV swing": 650000 }],
      top_driver: { Driver: "Grid tariff", "Input unit": "PKR/kWh", "Base input": 47.69, "Lower input": 38.152, "Upper input": 57.228, "Lower multiplier": 0.8, "Upper multiplier": 1.2, "Lower-case NPV": 800000, "Base NPV": 1100000, "Upper-case NPV": 1450000, "Lower NPV change": -300000, "Upper NPV change": 350000, "NPV swing": 650000 },
      base_npv_pkr: 1100000,
      download_csv: "Driver,Base NPV\nGrid tariff,1100000\n",
      warning: "Sensitivity changes one documented input at a time."
    }) });
  });
  await page.route("**/api/analysis/uncertainty", async (route) => {
    advancedRequests.push("uncertainty");
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({
      summary: { requested_runs: 300, valid_runs: 300, failed_runs: 0, random_seed: 12345, positive_npv_frequency_percent: 82.3, standard_error_percentage_points: 2.2, confidence_interval_low_percent: 78.0, confidence_interval_high_percent: 86.6, convergence_indicator: "Screening frequency is reasonably stable", payback_within_target_frequency_percent: 74.0, npv_p10_pkr: -100000, npv_median_pkr: 900000, npv_p90_pkr: 1900000, annual_bill_p10_pkr: 90000, annual_bill_median_pkr: 140000, annual_bill_p90_pkr: 230000, leading_drivers: ["tariff_outlook_multiplier"], driver_correlations: [{ driver: "tariff_outlook_multiplier", correlation: 0.72, direction: "Higher sampled values increased NPV" }], battery_npv: { p10_pkr: -250000, median_pkr: 50000, p90_pkr: 310000 }, warning: "A screening range, not a prediction." },
      npv_values: [-100000, 400000, 900000, 1200000, 1900000],
      runs_preview: [{ run: 1, npv_pkr: 900000, simple_payback_years: 6.4, annual_bill_after_solar_pkr: 140000, upfront_cost_pkr: 1600000, export_share_percent: 12.2, incremental_battery_npv_pkr: 50000 }],
      assumption_definitions: [{ Variable: "Grid tariff", Distribution: "Triangular", Lower: 0.8, Central: 1, Upper: 1.3, Rationale: "Tariff uncertainty" }],
      downloads: { runs_csv: "run,npv_pkr\n1,900000\n", sampled_inputs_csv: "run,tariff\n1,1\n" }
    }) });
  });
  await page.goto("/calculator/?mode=recommend");
  await expect(
    page.getByRole("heading", { name: "Where will solar work for you?" })
  ).toBeVisible();

  await expect(page.locator(".workspace-rail")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Calculator progress" })).toHaveCount(1);
  expect(await page.locator(".workspace-main").evaluate((element) => getComputedStyle(element).marginLeft)).toBe("0px");

  await page.getByRole("button", { name: /Continue/ }).click();
  await expect(page.getByLabel("Average monthly electricity use")).toBeVisible();
  await page.getByLabel("Average monthly electricity use").fill("800");
  await expect(page.getByText("Seasonal profile applied")).toBeVisible();
  await page.getByRole("button", { name: "12-month detail" }).click();
  const monthGrid = page.locator(".month-grid");
  await expect(monthGrid.locator("input")).toHaveCount(12);
  const monthly = await monthGrid.locator("input").evaluateAll(
    (inputs) => inputs.map((input) => Number(input.value))
  );
  const january = monthly[0];
  const july = monthly[6];
  expect(january).toBeLessThan(800);
  expect(july).toBeGreaterThan(800);
  expect(monthly.reduce((total, value) => total + value, 0) / 12).toBeCloseTo(800, 0);
  await page.getByRole("button", { name: /Continue/ }).click();
  await expect(page.getByRole("heading", { name: "What should your bill become?" })).toBeVisible();
  await expect(page.getByLabel("Current average monthly bill")).toHaveValue("");
  await page.locator(".tariff-details summary").click();
  await expect(page.locator(".tariff-details tbody tr")).toHaveCount(9);
  await expect(page.getByText(/Actual bills may also include taxes/)).toBeVisible();

  await page.getByRole("button", { name: /Continue/ }).click();
  await page.getByLabel("Total roof area").fill("90");
  await page.getByRole("button", { name: "Include outage backup" }).click();
  await expect(page.getByLabel("Desired backup")).toBeVisible();
  await page.getByRole("button", { name: /Continue/ }).click();
  await expect(page.getByRole("combobox", { name: "Equipment pricing", exact: true })).toBeVisible();
  await page.getByRole("button", { name: /Continue/ }).click();
  await expect(page.getByRole("heading", { name: "Your brief. Ready for a decision." })).toBeVisible();
  await page.getByRole("button", { name: "Edit electricity use", exact: true }).click();
  await expect(page.locator(".month-grid input").first()).toHaveValue(String(monthly[0]));
  await page.getByRole("navigation", { name: "Calculator progress" }).getByRole("button", { name: "Review & calculate", exact: true }).click();
  await page.getByRole("button", { name: "Calculate my decision" }).click();
  await expect(page.getByRole("status")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "My solar decision" })
  ).toBeVisible({ timeout: 300_000 });

  await expect(page.locator(".verdict-word")).not.toBeEmpty();
  await expect(page.getByText("Solar array", { exact: true })).toBeVisible();
  const capacities = page.locator(".atlas-capacity-cards > div > strong");
  const solarKw = Number.parseFloat((await capacities.nth(0).innerText()).replaceAll(",", ""));
  const inverterKw = Number.parseFloat((await capacities.nth(1).innerText()).replaceAll(",", ""));
  expect(solarKw).toBeGreaterThan(0);
  expect(inverterKw).toBeGreaterThanOrEqual(solarKw);
  await expect(page.getByRole("heading", { name: "How the inverter is sized" })).toBeVisible();
  await expect(page.locator(".inverter-sizing-explanation")).toContainText("covers the full panel nameplate capacity");
  await expect(page.locator(".inverter-sizing-explanation")).toContainText("Backup power check");
  const equipment = page.locator(".catalogue-inverter-selection");
  await expect(equipment).toContainText("Selected from the dated price catalogue");
  await expect(equipment.getByRole("link", { name: "View source listing" }).first()).toHaveAttribute("href", /^https:\/\//);
  if (await equipment.getByText(/Extrapolated estimate/).count()) {
    await expect(equipment).toContainText("unlisted capacity estimate");
  }
  await page.screenshot({ path: test.info().outputPath("inverter-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  await expect(capacities.nth(1)).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("inverter-mobile.png"), fullPage: true });
  await page.setViewportSize({ width: 1280, height: 800 });
  const component = page.locator(".atlas-component-decisions details").first();
  await component.locator("summary").click();
  await expect(component.locator("dl")).toBeVisible();
  await page.getByRole("button", { name: "Compare plans" }).click();
  await expect(page.getByRole("heading", { name: "See the trade-offs, not just the winner" })).toBeVisible();
  const planLabel = page.locator(".plan-card > span").first();
  await expect(planLabel).toBeVisible();
  const planLabelTypography = await planLabel.evaluate((element) => {
    const style = window.getComputedStyle(element);
    return {
      fontFamily: style.fontFamily,
      fontSize: Number.parseFloat(style.fontSize),
      letterSpacing: Number.parseFloat(style.letterSpacing) || 0,
      textTransform: style.textTransform,
    };
  });
  expect(planLabelTypography.fontSize).toBeGreaterThanOrEqual(12);
  expect(planLabelTypography.fontFamily.toLowerCase()).not.toMatch(/mono|consolas/);
  expect(planLabelTypography.letterSpacing).toBeLessThanOrEqual(1);
  expect(planLabelTypography.textTransform).toBe("none");
  await page.getByRole("button", { name: "Battery & backup" }).click();
  await expect(page.getByRole("heading", { name: "How battery capacity was calculated" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Energy and power must both pass" })).toBeVisible();
  await page.getByRole("button", { name: "Bills & energy" }).click();
  await expect(page.getByText("Expect additional utility charges")).toBeVisible();
  await expect(page.getByText("Monthly bill accounting")).toBeVisible();
  await expect(page.getByText("Tariff and settlement assumptions")).toBeVisible();
  await page.getByRole("button", { name: /Risks \(/ }).click();
  await expect(page.getByRole("heading", { name: "What could change this answer" })).toBeVisible();
  await page.getByRole("button", { name: "Sensitivity & Monte Carlo" }).click();
  await expect(page.getByRole("button", { name: "Run sensitivity analysis" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Run Monte Carlo simulation" })).toBeVisible();
  expect(advancedRequests).toEqual([]);
  await page.getByRole("button", { name: "Run sensitivity analysis" }).click();
  await expect(page.getByRole("heading", { name: "What changed, and how NPV responded" })).toBeVisible();
  expect(advancedRequests).toEqual(["sensitivity"]);
  await page.getByRole("button", { name: "Run Monte Carlo simulation" }).click();
  await expect(page.getByRole("heading", { name: "Which uncertain inputs moved NPV most?" })).toBeVisible();
  expect(advancedRequests).toEqual(["sensitivity", "uncertainty"]);
  await page.getByRole("button", { name: "Evidence & downloads" }).click();
  await expect(page.getByText("Decision-rule evidence")).toBeVisible();
  await expect(page.getByRole("button", { name: /Configuration/ })).toBeVisible();
  await expect.poll(() => page.evaluate(() => Boolean(
    window.localStorage.getItem("greeninvest-public-result-v6")
  ))).toBe(true);
  await page.reload();
  await expect(page.getByRole("heading", { name: "My solar decision" })).toBeVisible();
  const reportDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export report", exact: true }).click();
  expect((await reportDownload).suggestedFilename()).toBe("greeninvest-report.md");
  await page.getByRole("button", { name: "Battery & backup", exact: true }).click();
  await page.getByRole("button", { name: "Recommendation", exact: true }).click();
  await expect(page.locator(".workspace-rail")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Decision result sections" })).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Recommendation", exact: true })).toHaveAttribute("aria-pressed", "true");
  const feedback = page.locator(".feedback-panel");
  await expect(feedback.getByRole("group", { name: "Are you currently considering solar?" })).toHaveCount(0);
  await feedback.getByRole("group", { name: "Was this recommendation useful?" }).getByRole("button", { name: "Partly", exact: true }).click();
  await expect(feedback.getByRole("group", { name: "Are you currently considering solar?" })).toBeVisible();
  await expect(feedback.getByRole("checkbox")).not.toBeChecked();
  await expect(feedback.getByRole("button", { name: "Submit anonymous feedback" })).toBeDisabled();
  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of ["Recommendation", "Compare plans", "Battery & backup", "Bills & energy", "Sensitivity & Monte Carlo", "Evidence & downloads"]) {
    await page.getByRole("button", { name, exact: true }).click();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), name).toBe(true);
    expect(await page.locator(".result-section p").evaluateAll((elements) => elements.every((element) => !element.getClientRects().length || parseFloat(getComputedStyle(element).fontSize) >= 13)), name).toBe(true);
  }
  await page.getByRole("button", { name: /Risks \(/ }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
});

test("city search filters by partial city names", async ({ page }) => {
  await page.goto("/calculator/?mode=recommend");
  const citySearch = page.getByRole("combobox", { name: "City" });
  await citySearch.fill("isla");
  await page.getByRole("option", { name: /Rawalpindi\/Islamabad/ }).click();
  await expect(citySearch).toHaveValue("Rawalpindi/Islamabad");
  await expect(page.getByText(/Using the Rawalpindi\/Islamabad/)).toBeVisible();
});

test("an explicit bill target is submitted as a mandatory limit", async ({ page }) => {
  let submitted = null;
  const captureCalculation = async (route) => {
    submitted = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        job_id: "bill-target-contract-test",
        status: "failed",
        stage: "Stopped after request capture",
        progress_detail: "",
        elapsed_seconds: 0,
        cached: false,
        error: "Request captured by the browser test.",
      }),
    });
  };
  await page.route("**/api/calculations/sync", captureCalculation);
  await page.route("**/api/calculations", captureCalculation);

  await page.goto("/calculator/?mode=recommend");
  await page.getByRole("button", { name: "Bill goal", exact: true }).click();
  await page.getByLabel("Desired bill outcome").selectOption("Target average monthly bill");
  await page.getByRole("spinbutton", { name: "Target average monthly bill" }).fill("10000");
  await expect(page.getByText("This is a hard limit.")).toBeVisible();
  await page.getByRole("button", { name: "Review & calculate", exact: true }).click();
  await page.getByRole("button", { name: "Calculate my decision" }).click();

  await expect.poll(() => submitted?.config?.bill_target_requirement_mode).toBe("mandatory");
  expect(submitted.config.target_average_monthly_bill_pkr).toBe(10000);
});

test("logo and market price controls work on desktop and mobile", async ({ page, request }) => {
  await page.goto("/");
  const logo = page.locator(".brand-mark img").first();
  await expect.poll(() => logo.evaluate((img) => img.complete && img.naturalWidth > 0)).toBe(true);
  await page.goto("/calculator/?mode=recommend");
  await page.getByRole("button", { name: "Equipment pricing", exact: true }).click();
  await expect(page.getByText(/Prices observed/)).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Equipment pricing", exact: true })).toHaveValue("average");
  await page.getByRole("combobox", { name: "Equipment pricing", exact: true }).selectOption("tier");
  await expect(page.getByRole("radio")).toHaveCount(5);
  for (const name of ["Economy", "Value", "Balanced", "Higher spend", "Premium spend"]) {
    await page.getByRole("radio", { name, exact: true }).check();
    await expect(page.getByRole("radio", { name, exact: true })).toBeChecked();
  }
  await page.getByRole("combobox", { name: "Equipment pricing", exact: true }).selectOption("components");
  const catalogue = await (await request.get("/api/pricing")).json();
  const battery = catalogue.products.find((p) => p.kind === "battery" && p.eligible && p.name.includes("Phoenix"));
  const batteryGroup = page.getByRole("group", { name: "LiFePO4 battery", exact: true });
  await batteryGroup.getByRole("searchbox").fill("Phoenix");
  await batteryGroup.getByRole("combobox").selectOption(battery.id);
  await expect(batteryGroup.getByRole("link", { name: "View source listing" })).toHaveAttribute("href", battery.source_url);
  await batteryGroup.getByRole("spinbutton").fill("42000");
  await page.getByRole("button", { name: "Design limits", exact: true }).click();
  await page.getByText("Match recurring charges on your electricity bill").click();
  await page.getByLabel("Additional recurring unit charges").fill("3.5");
  await page.getByLabel("Tax on modelled bill subtotal").fill("18");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 2)).toBe(true);
  await page.screenshot({ path: "test-results/market-pricing-mobile.png", fullPage: true });
  let submitted;
  const capture = async (route) => {
    submitted = route.request().postDataJSON();
    await route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: "Captured inputs for browser validation" }) });
  };
  await page.route("**/api/calculations", capture);
  await page.route("**/api/calculations/sync", capture);
  await page.getByRole("button", { name: "Review & calculate", exact: true }).click();
  await page.getByRole("button", { name: "Calculate my decision" }).click();
  await expect.poll(() => submitted?.config?.manual_battery_rate).toBe(42000);
  expect(submitted.config.market_battery_id).toBe(battery.id);
  expect(submitted.config.market_snapshot_id).toBe(catalogue.snapshot_id);
  expect(submitted.config.additional_charge_pkr_kwh).toBe(3.5);
  expect(submitted.config.tax_percent).toBe(18);
  await page.getByRole("button", { name: "Design limits", exact: true }).click();
  await page.getByText("Advanced financial and tariff assumptions", { exact: false }).click();
  await page.locator(".file-import input").setInputFiles({ name: "historical-config.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify({ configuration: { city: "Lahore" } })) });
  await expect(page.getByLabel("Additional recurring unit charges")).toHaveValue("0");
  await page.getByRole("button", { name: "Equipment pricing", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Equipment pricing", exact: true })).toHaveValue("catalogue");
});

test("calculator exposes a useful non-JavaScript fallback", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto("/calculator/?mode=recommend");
  await expect(page.getByRole("heading", { name: "Your solar decision workspace is available." })).toBeVisible();
  await expect(page.getByText(/JavaScript is required to run the personalised calculation/)).toBeVisible();
  await expect(page.getByText("Opening your decision workspace…")).toHaveCount(0);
  await context.close();
});

test("quote mode and mobile navigation are usable", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/calculator/?mode=quote");

  await expect(page.getByText("Your installer quote, considered")).toBeVisible();
  await expect(page.getByLabel("Quoted solar size")).toBeVisible();
  await expect(page.getByLabel("Total solar quote")).toBeVisible();

  await expect(page.locator(".workspace-rail")).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Calculator progress" })).toHaveCount(1);
  await expect(page.getByRole("link", { name: "GreenInvest Pakistan home", exact: true })).toBeVisible();
  const energyChapter = page.getByRole("button", { name: "Electricity use", exact: true });
  await energyChapter.focus();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Give your energy a shape." })
  ).toBeVisible();

  await expect(page.getByRole("heading", { name: "Give your energy a shape." })).toBeFocused();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
  expect(overflow).toBeLessThanOrEqual(1);
});

test("studio journeys preserve inputs and mobile home navigation is keyboard accessible", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  const menu = page.getByRole("button", { name: "Open navigation" });
  await menu.click();
  const navigation = page.getByRole("navigation", { name: "Mobile navigation" });
  await expect(navigation).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(navigation).toBeHidden();
  await expect(menu).toBeFocused();
  const logo = page.locator(".studio-nav img");
  expect(await logo.evaluate((image) => image.complete && image.naturalWidth > 0)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.goto("/calculator/?mode=recommend");
  await page.getByLabel("Property type").selectOption("Commercial");
  await page.getByRole("button", { name: "Check an installer quote", exact: true }).click();
  await expect(page.getByLabel("Quoted solar size")).toBeVisible();
  await expect(page.getByLabel("Property type")).toHaveValue("Commercial");
  await expect(page).toHaveURL(/mode=quote/);
  await page.getByRole("button", { name: "Recommend a system", exact: true }).click();
  await expect(page.getByLabel("Quoted solar size")).toHaveCount(0);
  await expect(page.getByLabel("Property type")).toHaveValue("Commercial");
  await expect(page).toHaveURL(/mode=recommend/);
  expect(await page.locator(".step-content").evaluate((element) => getComputedStyle(element).animationName)).toBe("none");
  expect(await page.getByLabel("Property type").evaluate((element) => parseFloat(getComputedStyle(element).fontSize))).toBeGreaterThanOrEqual(16);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("calculation submission provides immediate progress and protects active inputs", async ({ page }) => {
  let release;
  const gate = new Promise((resolve) => { release = resolve; });
  let submissions = 0;
  const hold = async (route) => {
    submissions += 1;
    await gate;
    await route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: "Temporary test failure" }) });
  };
  await page.route("**/api/calculations", hold);
  await page.route("**/api/calculations/sync", hold);
  await page.goto("/calculator/?mode=recommend");
  await page.getByRole("button", { name: "Review & calculate", exact: true }).click();
  await page.getByRole("button", { name: "Calculate my decision" }).click();
  await expect(page.getByRole("status")).toBeVisible();
  await expect(page.locator("section.calculator")).toHaveAttribute("inert", "");
  expect(submissions).toBe(1);
  release();
  await expect(page.getByText("Temporary test failure", { exact: true })).toBeVisible();
  await expect(page.locator("section.calculator")).not.toHaveAttribute("inert", "");
});

test("appliances preserve bills, persist across reloads and drive the engine", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/calculator/?mode=recommend");
  const click = name => page.getByRole("button", {name, exact:true}).click();
  await click("Electricity use");
  await click("Appliances");
  await click("+ Add appliance");
  await page.getByLabel("Choose a starting point").selectOption("Ceiling fan");
  await page.getByLabel("Room or area").fill("Bedroom");
  await page.getByLabel("Quantity", {exact:true}).fill("4");
  await page.getByLabel("Keep on during outages").check();
  await click("Summer");
  await click("Add to home");
  await expect(page.locator(".ap-overview")).toContainText("549 kWh per year");
  await click("Duplicate");
  await expect(page.locator(".ap article")).toHaveCount(2);
  await page.locator(".ap article").last().getByText("Remove").click();
  await click("Undo");
  await page.locator(".ap article").last().getByText("Remove").click();
  await click("Typical month");
  await expect(page.getByLabel("Average monthly electricity use")).toHaveValue("600");
  await click("Appliances");
  await page.reload();
  await click("Electricity use");
  await click("Edit");
  await click("All year");
  await click("Save changes");
  await expect(page.locator(".ap-overview")).toContainText("1,095 kWh per year");
  await page.setViewportSize({width:390,height:844});
  await click("Edit");
  expect(await page.locator("dialog").evaluate(e => e.scrollWidth <= e.clientWidth + 1)).toBeTruthy();
  await click("Cancel");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 2)).toBeTruthy();
  await page.screenshot({path:"test-results/appliances-mobile.png",fullPage:true});
  await page.setViewportSize({width:1360,height:920});
  await page.screenshot({path:"test-results/appliances.png",fullPage:true});
  await click("Review & calculate");
  await click("Calculate my decision");
  await expect(page.getByRole("heading",{name:"My solar decision"})).toBeVisible({timeout:120000});
  const result = await page.evaluate(() => JSON.parse(localStorage.getItem("greeninvest-public-result-v6")));
  const config = JSON.parse(result.downloads.configuration_json).configuration;
  expect(config.estimate_mode).toBe("Detailed appliance analysis");
  expect(config.monthly_consumption_kwh[0]).toBeCloseTo(93);
  expect(config.critical_load_kw).toBeCloseTo(.3);
  expect(config.critical_surge_load_kw).toBeCloseTo(.325);
  expect(config.appliance_entries[0].category).toBe("Bedroom");
  const saved = JSON.parse(result.downloads.saved_exact_plan_json);
  expect(saved.exact_configuration.appliance_entries).toEqual(config.appliance_entries);
  await click("Edit inputs");
  await click("Electricity use");
  await click("Typical month");
  await click("Design limits");
  await page.getByText("Advanced financial and tariff assumptions", {exact:false}).click();
  await page.locator(".file-import input").setInputFiles({name:"home.json", mimeType:"application/json", buffer:Buffer.from(result.downloads.saved_exact_plan_json)});
  await click("Electricity use");
  await expect(page.locator(".ap-overview")).toContainText("1,095 kWh per year");
});

test("bad drafts and denied storage do not block editing", async ({page}) => {
  await page.addInitScript(() => {
    localStorage.setItem("greeninvest-public-draft-v5","{");
    Storage.prototype.setItem = () => { throw new DOMException("Full","QuotaExceededError"); };
  });
  await page.goto("/calculator/");
  await page.getByRole("button",{name:"Electricity use",exact:true}).click();
  await expect(page.getByText(/Storage unavailable/)).toBeAttached();
  await page.getByLabel("Average monthly electricity use").fill("820");
  await expect(page.getByLabel("Average monthly electricity use")).toHaveValue("820");
});
