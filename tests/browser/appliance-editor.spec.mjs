import { expect, test } from "playwright/test";
import { readFile } from "node:fs/promises";

async function openPlanner(page) {
  await page.goto("/");
  await page
    .getByRole("button", { name: /Build my recommendation/ })
    .click();
  await expect(
    page.getByRole("heading", { name: "My Decision", exact: true })
  ).toBeVisible();
  await expect(page.getByLabel("City", { exact: true }).last()).toBeVisible();
  const main = page.locator('[data-testid="stMain"]');
  await expect
    .poll(() => main.evaluate((element) => Math.abs(element.scrollTop)))
    .toBeLessThanOrEqual(1);
}

async function chooseRadio(group, name) {
  const radio = group.getByRole("radio", { name, exact: true });
  if (!(await radio.isChecked())) {
    await radio.locator("xpath=../..").click();
    await expect(radio).toBeChecked();
  }
}

async function chooseComboboxOption(page, label, option) {
  const control = page.getByRole("combobox", { name: label, exact: true });
  await expect(control).toHaveCount(1);
  // Typing filters the React Aria combobox; ArrowDown opens the filtered list.
  await control.fill(option);
  await control.press("ArrowDown");
  const choice = page.getByRole("option", { name: option, exact: true });
  await expect(choice).toBeVisible();
  await choice.dispatchEvent("click");
  await expect(
    page.getByRole("combobox", { name: label, exact: true })
  ).toHaveValue(option);
}

async function selectGridCell(page, column, row = 0) {
  const canvas = page.getByTestId("data-grid-canvas");
  await expect(canvas).toBeVisible();
  const cell = page.getByTestId(`glide-cell-${column}-${row}`);
  for (let attempt = 0; attempt < 3; attempt += 1) {
    await canvas.evaluate((element) =>
      element.scrollIntoView({ block: "center", inline: "nearest" })
    );
    const box = await canvas.boundingBox();
    expect(box).not.toBeNull();
    await page.mouse.click(box.x + Math.min(box.width / 2, 500), box.y + 52);
    for (let index = 0; index < 20; index += 1) {
      await page.keyboard.press("ArrowLeft");
    }
    for (let index = 1; index < column; index += 1) {
      await page.keyboard.press("ArrowRight");
    }
    for (let index = 0; index < row; index += 1) {
      await page.keyboard.press("ArrowDown");
    }
    await page.waitForTimeout(50);
    if (
      (await cell.count()) === 1
      && (await cell.getAttribute("aria-selected")) === "true"
    ) return;
    await page.waitForTimeout(100);
  }
  await expect(cell).toHaveAttribute("aria-selected", "true");
}

async function editGridCell(page, column, value) {
  const cell = page.getByTestId(`glide-cell-${column}-0`);
  for (let attempt = 0; attempt < 3; attempt += 1) {
    await selectGridCell(page, column);
    await page.keyboard.press("Enter");
    const cellEditor = page
      .locator("input.gdg-input:visible, textarea.gdg-input:visible")
      .last();
    await expect(cellEditor).toBeVisible();
    await expect(cellEditor).toBeEnabled();
    await cellEditor.fill(String(value));
    await cellEditor.press("Enter");
    await expect(cell).toHaveText(String(value));
    await page.waitForTimeout(1_000);
    if ((await cell.textContent()) === String(value)) return;
  }
  await expect(cell).toHaveText(String(value));
}

async function setDetailedRowValues(page) {
  await editGridCell(page, 8, 321);
  await editGridCell(page, 9, 654);
  await editGridCell(page, 10, 11);
  await editGridCell(page, 13, 40);
  await editGridCell(page, 14, 40);
  await editGridCell(page, 15, 20);
  await editGridCell(page, 16, "Emergency");
}

async function setMaximumAtOnce(page, value) {
  await editGridCell(page, 6, value);
  await expect(
    page.getByText("Editor changes are not yet applied to the draft.", {
      exact: true
    })
  ).toBeVisible();
}

async function expectFirstRowValues(page) {
  const values = new Map([
    [1, "7"],
    [8, "321"],
    [9, "654"],
    [10, "11"],
    [13, "40"],
    [14, "40"],
    [15, "20"],
    [16, "Emergency"]
  ]);
  for (const [column, value] of values) {
    await selectGridCell(page, column);
    await expect(page.getByTestId(`glide-cell-${column}-0`)).toHaveText(value);
  }
}

async function metricNumber(page, label) {
  const metric = page
    .locator('[data-testid="stMetric"]')
    .filter({ hasText: label });
  await expect(metric).toHaveCount(1);
  const value = await metric.getByTestId("stMetricValue").innerText();
  return Number.parseFloat(value.replace(/[^0-9.-]/g, ""));
}

async function settledText(page, locator) {
  let previous = await locator.textContent();
  let stableSamples = 0;
  await expect
    .poll(
      async () => {
        await page.waitForTimeout(250);
        const current = await locator.textContent();
        stableSamples = current === previous ? stableSamples + 1 : 0;
        previous = current;
        return stableSamples;
      },
      { timeout: 10_000 }
    )
    .toBeGreaterThanOrEqual(3);
  return previous;
}

test("blank simultaneity rows remain independent in the live editor", async ({
  page
}) => {
  await openPlanner(page);
  await chooseComboboxOption(
    page,
    "Electricity-use input",
    "Detailed appliance analysis"
  );
  await editGridCell(page, 16, "");
  const before = await metricNumber(page, "Max simultaneous");
  await page.getByRole("button", {
    name: "Duplicate row",
    exact: true
  }).click();
  await expect(page.locator('[data-testid^="glide-cell-5-"]')).toHaveCount(4);
  await selectGridCell(page, 16, 0);
  await expect(page.getByTestId("glide-cell-16-0")).toHaveText("");
  await selectGridCell(page, 16, 3);
  await expect(page.getByTestId("glide-cell-16-3")).toHaveText("");
  const after = await metricNumber(page, "Max simultaneous");
  expect(after).toBeGreaterThan(before);
});

test("detailed appliance edits persist through structure, validation, navigation, and calculation", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  await expect(
    page.getByText(
      "Enter your electricity use and preferences, then calculate your decision.",
      { exact: true }
    )
  ).toBeVisible();

  await chooseComboboxOption(
    page,
    "Electricity-use input",
    "Detailed appliance analysis"
  );
  const editorHeading = page.getByRole("heading", {
    name: "Detailed appliance analysis",
    exact: true
  });
  await editorHeading.scrollIntoViewIfNeeded();
  await expect(editorHeading).toBeInViewport();

  const duplicate = page.getByRole("button", {
    name: "Duplicate row",
    exact: true
  });
  await expect(duplicate).toHaveCount(1);
  await duplicate.click();
  await expect(page.locator('[data-testid^="glide-cell-5-"]')).toHaveCount(4);
  await expect(editorHeading).toBeInViewport();

  await editGridCell(page, 1, 7);
  await setDetailedRowValues(page);
  const backupPreview = page.getByText(
    "Buffer preview · backup selection",
    { exact: false }
  );
  const backupBeforeToggle = await settledText(page, backupPreview);
  await selectGridCell(page, 3);
  await expect(page.getByTestId("glide-cell-3-0")).toHaveText("true");
  const firstBackup = page.getByRole("checkbox", {
    name: "Include LED lights (row 1) in outage backup",
    exact: true
  });
  await expect(firstBackup).toBeChecked();
  await firstBackup.evaluate((element) =>
    element.scrollIntoView({ block: "center", inline: "nearest" })
  );
  await firstBackup.locator("xpath=ancestor::label").click();
  await expect(firstBackup).not.toBeChecked();
  await expect(page.getByTestId("glide-cell-3-0")).toHaveText("false");
  await expect
    .poll(() => backupPreview.textContent(), { timeout: 10_000 })
    .not.toBe(backupBeforeToggle);
  const backupAfterToggleOff = await settledText(page, backupPreview);
  expect(backupAfterToggleOff).not.toBe(backupBeforeToggle);
  await firstBackup.evaluate((element) =>
    element.scrollIntoView({ block: "center", inline: "nearest" })
  );
  await firstBackup.locator("xpath=ancestor::label").click();
  await expect(firstBackup).toBeChecked();
  await expect(page.getByTestId("glide-cell-3-0")).toHaveText("true");
  await expect
    .poll(() => backupPreview.textContent(), { timeout: 10_000 })
    .not.toBe(backupAfterToggleOff);
  const backupAfterToggleOn = await settledText(page, backupPreview);
  expect(backupAfterToggleOn).not.toBe(backupAfterToggleOff);

  const calculate = page.getByRole("button", {
    name: "Calculate my decision",
    exact: true
  });
  await expect(calculate).toBeDisabled();
  await expect(page.getByText("Unapplied appliance edits", { exact: true })).toBeVisible();
  await duplicate.click();
  await expect(page.locator('[data-testid^="glide-cell-5-"]')).toHaveCount(5);
  await expectFirstRowValues(page);

  const removeSelector = page.getByRole("combobox", {
    name: "Row to remove",
    exact: true
  });
  await removeSelector.evaluate((element) =>
    element.scrollIntoView({ block: "center", inline: "nearest" })
  );
  await removeSelector.click();
  const copiedRowOption = page
    .getByRole("option")
    .filter({ hasText: "LED lights copy" })
    .first();
  await expect(copiedRowOption).toBeVisible();
  await copiedRowOption.dispatchEvent("click");
  await expect(removeSelector).toHaveValue(/LED lights copy/);
  await page.getByRole("button", { name: "Remove row", exact: true }).last().click();
  await expect(page.locator('[data-testid^="glide-cell-5-"]')).toHaveCount(4);
  await expectFirstRowValues(page);

  const apply = page.getByRole("button", {
    name: "Apply appliance changes",
    exact: true
  });
  await expect(apply).toHaveCount(1);
  await apply.click();
  await expect(
    page.getByText("Editor and draft are in sync.", { exact: true })
  ).toBeVisible();
  await expect(editorHeading).toBeInViewport();

  await setMaximumAtOnce(page, 8);
  await apply.click();
  await expect(
    page.getByText(
      "Appliance changes were not applied. Correct the highlighted row details below; every typed value remains in the editor.",
      { exact: true }
    )
  ).toBeVisible();
  await expect(page.getByText("Row 1 (LED lights)", { exact: false })).toContainText(
    "Max at once"
  );
  await expect(page.getByTestId("glide-cell-1-0")).toHaveText("7");
  await expect(page.getByTestId("glide-cell-6-0")).toHaveText("8");
  await expect(editorHeading).toBeInViewport();

  await setMaximumAtOnce(page, 7);
  await apply.click();
  await expect(
    page.getByText("Editor and draft are in sync.", { exact: true })
  ).toBeVisible();
  await expect(
    page.getByText("Appliance changes were not applied.", { exact: false })
  ).toHaveCount(0);

  await chooseRadio(
    page.getByRole("radiogroup", { name: "Workspace", exact: true }),
    "Battery & Backup"
  );
  await expect(page.locator(".gi-compact-header h1")).toHaveText("Battery & Backup");
  await expect(
    page.getByRole("heading", { name: "Battery & Backup", exact: true })
  ).toBeVisible();
  await chooseRadio(
    page.getByRole("radiogroup", { name: "Workspace", exact: true }),
    "My Decision"
  );
  await expect(page.locator(".gi-compact-header h1")).toHaveText("My Decision");
  await expect(editorHeading).toBeVisible();
  await expect(page.locator('[data-testid^="glide-cell-5-"]')).toHaveCount(4);
  await expectFirstRowValues(page);

  await expect(calculate).toBeEnabled();
  await calculate.click();
  await expect(page.getByText("Inputs and result are in sync")).toBeVisible({
    timeout: 240_000
  });
  await expect(
    page.getByText("Calculated from 4 applied appliances", { exact: false })
  ).toBeVisible();

  const selectedBeforeSave = await page
    .locator('[data-testid="stSidebar"]')
    .getByText("Selected:", { exact: false })
    .first()
    .textContent();
  await page.getByText("Draft and Session plans", { exact: true }).click();
  await page.getByLabel("Save exact displayed plan as", { exact: true }).fill(
    "Browser exact plan"
  );
  await page.getByRole("button", { name: "Save exact plan", exact: true }).click();
  await expect(page.getByText("Saved recommended plan", { exact: true })).toBeVisible();
  await page.getByRole("button", {
    name: "Open exact saved plan",
    exact: true
  }).click();
  await expect(
    page.getByText("Saved exact-plan view", { exact: true })
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Browser exact plan", exact: true })
  ).toBeVisible();
  const selectedAfterReload = await page
    .locator('[data-testid="stSidebar"]')
    .getByText("Displayed saved plan:", { exact: false })
    .first()
    .textContent();
  expect(selectedAfterReload).toBe(
    selectedBeforeSave?.replace("Selected:", "Displayed saved plan:")
  );

  await chooseRadio(
    page.getByRole("radiogroup", { name: "Workspace", exact: true }),
    "Methodology & Data"
  );

  async function downloadText(label) {
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: label, exact: true }).click()
    ]);
    return readFile(await download.path(), "utf8");
  }

  const configuration = JSON.parse(
    await downloadText("Plan configuration (JSON)")
  );
  const summary = await downloadText("Plan summary (CSV)");
  const markdown = await downloadText("Decision report (Markdown)");
  const identity = configuration.configuration_hash;
  expect(configuration.primary_plan.configuration_hash).toBe(identity);
  expect(summary).toContain(`configuration_hash,${identity}`);
  expect(markdown).toContain(`Configuration hash: \`${identity}\``);
  await page.close();
});
