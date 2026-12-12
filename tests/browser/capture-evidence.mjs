import { mkdir } from "node:fs/promises";
import path from "node:path";

import { chromium } from "playwright";

const baseURL = process.env.GREENINVEST_URL ?? "http://127.0.0.1:8000";
const outputDir = path.resolve("docs", "images");

async function openRecommendationJourney(page) {
  await page.goto(`${baseURL}/calculator/?mode=recommend`);
  await page.getByRole("heading", { name: "Where will solar work for you?" }).waitFor();
}

async function calculateRecommendation(page) {
  await page.getByRole("button", { name: /Continue/ }).click();
  await page.getByLabel("Average monthly electricity use").fill("550");
  await page.getByRole("button", { name: "Design limits", exact: true }).click();
  await page.getByLabel("Total roof area").fill("90");
  await page.getByRole("button", { name: "Equipment pricing", exact: true }).click();
  await page.getByText(/Prices observed/).waitFor();
  await page.getByRole("button", { name: "Review & calculate", exact: true }).click();
  await page.getByRole("button", { name: "Calculate my decision" }).click();
  await page
    .getByRole("heading", { name: "My solar decision" })
    .waitFor({ timeout: 180_000 });
}

async function captureResultTab(page, name, filename) {
  await page.getByRole("button", { name }).click();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(outputDir, filename) });
}

await mkdir(outputDir, { recursive: true });
const browser = await chromium.launch({ headless: true });

try {
  const desktop = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    deviceScaleFactor: 1
  });
  const page = await desktop.newPage();
  await page.addInitScript(() => window.localStorage.clear());
  await page.goto(baseURL);
  await page.getByRole("heading", { name: /A better\s*energy\s*decision/ }).waitFor();
  await page.screenshot({ path: path.join(outputDir, "homepage.png") });

  await openRecommendationJourney(page);
  await page.screenshot({ path: path.join(outputDir, "my-decision-inputs.png") });
  await calculateRecommendation(page);
  await page.screenshot({ path: path.join(outputDir, "my-decision-result.png") });
  await captureResultTab(page, "Battery & backup", "battery-backup.png");
  await captureResultTab(page, "Bills & energy", "compare-details.png");
  await captureResultTab(page, "Evidence & downloads", "methodology-data.png");
  await desktop.close();

  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1
  });
  const mobilePage = await mobile.newPage();
  await mobilePage.addInitScript(() => window.localStorage.clear());
  await mobilePage.goto(`${baseURL}/calculator/?mode=quote`);
  await mobilePage.getByText("Your installer quote, considered").waitFor();
  await mobilePage.screenshot({ path: path.join(outputDir, "mobile.png") });
  await mobile.close();
} finally {
  await browser.close();
}
