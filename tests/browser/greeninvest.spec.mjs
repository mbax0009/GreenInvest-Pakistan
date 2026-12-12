import { expect, test } from "playwright/test";

async function openPlanner(page) {
  await page.goto("/");
  await page
    .getByRole("button", { name: /Build my recommendation/ })
    .click();
  await expect(page.getByRole("heading", { name: "My Decision", exact: true })).toBeVisible();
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

async function waitForControlSettled(page, control, expectedValue) {
  let previousId = null;
  let stableSamples = 0;
  await expect
    .poll(
      async () => {
        if ((await control.count()) !== 1) {
          previousId = null;
          stableSamples = 0;
          return stableSamples;
        }
        const [currentId, currentValue] = await Promise.all([
          control.getAttribute("id"),
          control.inputValue()
        ]);
        if (currentValue !== expectedValue) {
          previousId = currentId;
          stableSamples = 0;
        } else if (currentId === previousId) {
          stableSamples += 1;
        } else {
          previousId = currentId;
          stableSamples = 0;
        }
        await page.waitForTimeout(200);
        return stableSamples;
      },
      { timeout: 15_000 }
    )
    .toBeGreaterThanOrEqual(3);
}

async function chooseComboboxOption(page, label, option) {
  const control = page.getByRole("combobox", { name: label, exact: true });
  await expect(control).toHaveCount(1);
  await expect(control).toBeEnabled();
  await control.evaluate((element) =>
    element.scrollIntoView({ block: "center", inline: "nearest" })
  );
  await page.waitForTimeout(100);
  // Typing filters the React Aria combobox; ArrowDown opens the filtered list.
  await control.fill(option);
  await control.press("ArrowDown");
  const choice = page.getByRole("option", { name: option, exact: true });
  await expect(choice).toBeVisible();
  await choice.dispatchEvent("click");
  await expect(
    page.getByRole("combobox", { name: label, exact: true })
  ).toHaveValue(option);
  await waitForControlSettled(
    page,
    page.getByLabel(label, { exact: true }),
    option
  );
}

async function fillNumber(page, label, value) {
  const control = page
    .getByLabel(label, { exact: true })
    .filter({ visible: true });
  await expect(control).toBeVisible();
  await expect(control).toBeEnabled();
  await control.fill(String(value));
  await page.keyboard.press("Tab");
}

async function openAdvancedAssumptions(page) {
  const period = page
    .getByLabel("Analysis period (years)", { exact: true })
    .filter({ visible: true });
  if (!(await period.isVisible())) {
    const advanced = page
      .locator('[data-testid="stExpander"]')
      .filter({ hasText: "Advanced assumptions" })
      .first();
    await expect(advanced).toBeVisible();
    await advanced.locator("summary").click();
  }
  await expect(period).toBeVisible();
}

async function calculate(page) {
  await page.getByRole("button", {
    name: "Calculate my decision",
    exact: true
  }).click();
  await expect(
    page
      .locator('[data-testid="stSidebar"]')
      .getByText(/Inputs and result are in sync|No mandatory-compliant recommendation/)
  ).toBeVisible({
    timeout: 240_000
  });
}

function selectedPlanCaption(page) {
  return page
    .locator('[data-testid="stSidebar"]')
    .getByText("Selected:", { exact: false })
    .first();
}

async function openWorkspace(page, name) {
  await chooseRadio(
    page.getByRole("radiogroup", { name: "Workspace", exact: true }),
    name
  );
  await expect(page.locator(".gi-compact-header h1")).toHaveText(name);
}

async function expectDropdownAligned(page, label) {
  const control = page.getByLabel(label, { exact: true }).last();
  await control.scrollIntoViewIfNeeded();
  await control.click();
  const listbox = page.getByRole("listbox").last();
  await expect(listbox).toBeVisible();
  let geometry;
  await expect
    .poll(async () => {
      const [controlElement, listboxElement] = await Promise.all([
        control.elementHandle(),
        listbox.elementHandle()
      ]);
      if (!controlElement || !listboxElement) return false;
      geometry = await page.evaluate(
        ({ controlElement, listboxElement }) => {
          if (!controlElement.isConnected || !listboxElement.isConnected) return null;
          const toBox = (rectangle) => ({
            x: rectangle.x,
            y: rectangle.y,
            width: rectangle.width,
            height: rectangle.height
          });
          return {
            controlBox: toBox(controlElement.getBoundingClientRect()),
            listBox: toBox(listboxElement.getBoundingClientRect())
          };
        },
        { controlElement, listboxElement }
      );
      return geometry !== null;
    })
    .toBe(true);
  const { controlBox, listBox } = geometry;
  expect(controlBox).not.toBeNull();
  expect(listBox).not.toBeNull();
  // React Aria's listbox is inset inside its popover. Verify that the visible
  // options remain horizontally anchored to the control instead of comparing
  // the listbox's padded content edge with the control border.
  const horizontalOverlap =
    Math.min(listBox.x + listBox.width, controlBox.x + controlBox.width) -
    Math.max(listBox.x, controlBox.x);
  expect(horizontalOverlap).toBeGreaterThanOrEqual(
    Math.min(listBox.width, controlBox.width) * 0.8
  );
  const belowGap = Math.abs(listBox.y - (controlBox.y + controlBox.height));
  const aboveGap = Math.abs(controlBox.y - (listBox.y + listBox.height));
  expect(Math.min(belowGap, aboveGap)).toBeLessThanOrEqual(12);
  await page.keyboard.press("Escape");
}

async function setPageZoom(page, factor) {
  await page.keyboard.press("Control+0");
  const shortcut = factor < 1 ? "Control+-" : "Control++";
  const presses = factor === 1 ? 0 : 2;
  for (let index = 0; index < presses; index += 1) {
    await page.keyboard.press(shortcut);
  }
  await page.waitForTimeout(150);
}

async function setSidebar(page, open) {
  const sidebar = page.locator('[data-testid="stSidebar"]');
  const main = page.locator('[data-testid="stMain"]');
  const isOpen = async () => {
    const box = await sidebar.boundingBox();
    return Boolean(box && box.x >= -2 && box.width > 180);
  };
  const currentlyOpen = await isOpen();
  if (open && !currentlyOpen) {
    await sidebar.hover({ position: { x: 12, y: 12 } });
  } else if (!open && currentlyOpen) {
    // The v3 rail collapses when neither hovered nor focused.
    await main.focus();
    const mainBox = await main.boundingBox();
    expect(mainBox).not.toBeNull();
    await page.mouse.move(
      mainBox.x + Math.min(mainBox.width - 12, 320),
      mainBox.y + 12
    );
  }
  await expect.poll(isOpen).toBe(open);
  await expect(sidebar).toBeAttached();
  await page.waitForTimeout(250);
}

async function expectWorkspaceLabelsReadable(page) {
  const sidebar = page.locator('[data-testid="stSidebar"]');
  for (const name of [
    "My Decision",
    "Battery & Backup",
    "Compare & Details",
    "Methodology & Data"
  ]) {
    const text = sidebar
      .locator('label[data-testid="stRadioOption"]')
      .filter({ hasText: name })
      .locator("p");
    await expect(text).toBeVisible();
    const geometry = await text.evaluate((element) => ({
      clientWidth: element.clientWidth,
      scrollWidth: element.scrollWidth,
      value: element.textContent.trim()
    }));
    expect(geometry.value).toBe(name);
    expect(geometry.clientWidth).toBeGreaterThan(0);
    expect(geometry.scrollWidth).toBeLessThanOrEqual(geometry.clientWidth + 1);
  }
}

test("first launch is empty, then the calculated verdict precedes detail metrics", async ({
  page
}, testInfo) => {
  test.setTimeout(180_000);
  await openPlanner(page);
  await expect(page.getByText("Inputs and result are in sync")).toHaveCount(0);
  await expect(
    page.getByText(
      "Enter your electricity use and preferences, then calculate your decision.",
      { exact: true }
    )
  ).toBeVisible();
  await expect(page.getByText("Draft changes:", { exact: false })).toHaveCount(0);
  await expect(page.getByLabel("Proposed solar capacity (kW)")).toHaveCount(0);
  const header = page.locator(".gi-compact-header");
  await expect(header).toBeVisible();
  const box = await header.boundingBox();
  // The v3 premium header includes four decision facts without becoming a hero.
  expect(box.height).toBeLessThanOrEqual(140);
  const mode = page.getByRole("radiogroup", {
    name: "What would you like to do?"
  });
  const city = page.getByLabel("City", { exact: true }).last();
  for (const control of [mode, city]) {
    const controlBox = await control.boundingBox();
    expect(controlBox).not.toBeNull();
    expect(controlBox.y).toBeGreaterThanOrEqual(0);
    expect(controlBox.y).toBeLessThan(testInfo.project.use.viewport.height);
  }
  await expect(page.locator(".gi-verdict")).toHaveCount(0);
  await calculate(page);
  await expect(page.locator(".gi-verdict")).toBeVisible();
  const verdictBeforeMetrics = await page.evaluate(() => {
    const verdict = document.querySelector(".gi-verdict");
    const metric = document.querySelector(".gi-card");
    if (!verdict || !metric) return false;
    return Boolean(
      verdict.compareDocumentPosition(metric) & Node.DOCUMENT_POSITION_FOLLOWING
    );
  });
  expect(verdictBeforeMetrics).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("my-decision.png"),
    fullPage: true
  });
});

test("change, revert, navigation, and calculate follow the draft contract", async ({ page }) => {
  test.setTimeout(180_000);
  await openPlanner(page);
  const mode = page.getByRole("radiogroup", {
    name: "What would you like to do?"
  });
  await chooseRadio(mode, "Check an installer quotation");
  await expect(page.getByLabel("Proposed solar capacity (kW)")).toBeVisible();
  await openWorkspace(page, "Compare & Details");
  await expect(page.getByText("Draft changes:", { exact: false })).toBeVisible();
  await openWorkspace(page, "My Decision");
  await chooseRadio(
    page.getByRole("radiogroup", { name: "What would you like to do?" }),
    "Recommend a system for me"
  );
  await expect(page.getByLabel("Proposed solar capacity (kW)")).toHaveCount(0);
  await openWorkspace(page, "Battery & Backup");
  await expect(page.getByText("Inputs and result are in sync")).toHaveCount(0);
  await openWorkspace(page, "My Decision");

  await chooseRadio(
    page.getByRole("radiogroup", { name: "What would you like to do?" }),
    "Check an installer quotation"
  );
  await openWorkspace(page, "Compare & Details");
  await expect(page.getByText("Draft changes:", { exact: false })).toBeVisible();
  await openWorkspace(page, "My Decision");
  await expect(page.getByLabel("Proposed solar capacity (kW)")).toBeVisible();
  await fillNumber(page, "Solar equipment quote (PKR)", 500_000);

  const calculate = page.getByRole("button", {
    name: "Calculate my decision",
    exact: true
  });
  await calculate.scrollIntoViewIfNeeded();
  const scrollBefore = await page.evaluate(() => window.scrollY);
  await calculate.click();
  await expect(page.getByText("Inputs and result are in sync")).toBeVisible({
    timeout: 240_000
  });
  const scrollAfter = await page.evaluate(() => window.scrollY);
  expect(Math.abs(scrollAfter - scrollBefore)).toBeLessThanOrEqual(350);
});

test("dropdown portals stay anchored at 80, 100, and 125 percent zoom with sidebar states", async ({
  page
}) => {
  await openPlanner(page);
  for (const zoom of [0.8, 1, 1.25]) {
    await setPageZoom(page, zoom);
    await setSidebar(page, true);
    await expectWorkspaceLabelsReadable(page);
    await expectDropdownAligned(page, "City");
    await setSidebar(page, false);
    await expectDropdownAligned(page, "City");
  }
  await setPageZoom(page, 1);
  await setSidebar(page, true);
  await openAdvancedAssumptions(page);
  await expectDropdownAligned(page, "Financial outlook");
});

test("mobile layout has no horizontal overflow and keeps dropdown alignment", async ({
  page
}, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openPlanner(page);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
  expect(overflow).toBeLessThanOrEqual(1);
  await expectDropdownAligned(page, "City");
  await page.screenshot({
    path: testInfo.outputPath("mobile-390.png"),
    fullPage: true
  });
});

test("all workspaces render, controls are named, and internals stay off consumer pages", async ({
  page
}) => {
  test.setTimeout(180_000);
  const consoleErrors = [];
  page.on("console", (message) => {
    if (message.type() === "error") consoleErrors.push(message.text());
  });
  await openPlanner(page);
  await calculate(page);
  await expect(page.locator('section[data-testid="stMain"]')).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Calculate my decision", exact: true })
  ).toBeVisible();
  await expect(
    page.getByRole("radiogroup", { name: "What would you like to do?" })
  ).toBeVisible();
  await expect(page.locator("text=/candidate count|configuration_hash/i")).toHaveCount(0);
  const pages = [
    "Battery & Backup",
    "Compare & Details"
  ];
  for (const name of pages) {
    await openWorkspace(page, name);
    await expect(page.locator("text=/candidate count|configuration_hash/i")).toHaveCount(0);
  }
  await openWorkspace(page, "Compare & Details");
  for (const name of ["Options", "Bills & savings", "Risks", "Advanced"]) {
    await expect(page.getByRole("tab", { name, exact: true })).toBeVisible();
  }
  await openWorkspace(page, "Methodology & Data");
  expect(consoleErrors).toEqual([]);
});

test("mandatory bill target keeps one primary plan across every workspace", async ({
  page
}) => {
  test.setTimeout(180_000);
  await openPlanner(page);
  await chooseComboboxOption(
    page,
    "How much should the grid bill fall?",
    "Target average monthly bill"
  );
  await fillNumber(page, "Target average bill (PKR/month)", 20_000);
  await chooseComboboxOption(page, "Bill-target priority", "Mandatory");
  await calculate(page);

  const selected = await selectedPlanCaption(page);
  const expected = await selected.textContent();
  expect(expected).toContain("Selected:");
  await expect(
    page.getByText("NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS", {
      exact: true
    })
  ).toHaveCount(0);
  for (const workspace of [
    "Battery & Backup",
    "Compare & Details",
    "Methodology & Data",
    "My Decision"
  ]) {
    await openWorkspace(page, workspace);
    await expect(selectedPlanCaption(page)).toHaveText(expected);
  }
});

test("mandatory peak bill target uses the peak month and exposes its gap", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  await chooseComboboxOption(
    page,
    "How much should the grid bill fall?",
    "Maximum acceptable peak-month bill"
  );
  await fillNumber(page, "Peak-month maximum (PKR, 0 if unused)", 15_000);
  await chooseComboboxOption(page, "Bill-target priority", "Mandatory");
  await openAdvancedAssumptions(page);
  await fillNumber(page, "Analysis period (years)", 1);
  await calculate(page);

  const billTargetTable = page.getByRole("table").filter({ hasText: "Peak-month bill" });
  await expect(billTargetTable).toContainText("PKR 15,000");
  await expect(billTargetTable).toContainText("Gap above target");
  await expect(billTargetTable).toContainText(/MET|NOT MET/);

  const noFeasible = page.getByText(
    "NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS",
    { exact: true }
  );
  if (await noFeasible.count()) {
    await expect(selectedPlanCaption(page)).toHaveCount(0);
    await expect(
      page.getByText("Closest-alternative bill-target diagnosis", { exact: true })
    ).toBeVisible();
  } else {
    await expect(billTargetTable.getByRole("cell", { name: "MET", exact: true })).toBeVisible();
    await expect(selectedPlanCaption(page)).toBeVisible();
  }
});

test("mandatory backup returns a battery-equipped compliant primary plan", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  const backupSwitch = page.getByLabel("Outage backup required", { exact: true });
  await backupSwitch.scrollIntoViewIfNeeded();
  await backupSwitch.locator("xpath=ancestor::label[1]").click();
  await expect(backupSwitch).toBeChecked();
  await chooseComboboxOption(page, "Backup priority", "Mandatory");
  await fillNumber(page, "Required hours", 2);
  await fillNumber(page, "Critical running load (kW)", 0.8);
  await fillNumber(page, "Critical surge load (kW)", 1.5);
  await fillNumber(page, "Maximum upfront budget (PKR)", 20_000_000);
  await openAdvancedAssumptions(page);
  await fillNumber(page, "Analysis period (years)", 1);
  await calculate(page);

  await expect(selectedPlanCaption(page)).toContainText("battery");
  await expect(
    page.getByText("NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS", {
      exact: true
    })
  ).toHaveCount(0);
});

test("conflicting mandatory bill and budget rules show no feasible primary", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  await openAdvancedAssumptions(page);
  await expect(page.getByLabel("Budget priority", { exact: true })).toBeVisible();
  await page.waitForTimeout(500);
  await chooseComboboxOption(page, "Budget priority", "Mandatory");
  await openAdvancedAssumptions(page);
  await fillNumber(page, "Analysis period (years)", 1);
  await fillNumber(page, "Maximum upfront budget (PKR)", 1);
  await chooseComboboxOption(
    page,
    "How much should the grid bill fall?",
    "Target average monthly bill"
  );
  await fillNumber(page, "Target average bill (PKR/month)", 0);
  await chooseComboboxOption(page, "Bill-target priority", "Mandatory");
  await calculate(page);

  await expect(
    page.getByText("NO FEASIBLE PLAN MEETS ALL MANDATORY REQUIREMENTS", {
      exact: true
    }).first()
  ).toBeVisible();
  await expect(selectedPlanCaption(page)).toHaveCount(0);
  await expect(
    page.getByText("No mandatory-compliant primary recommendation.", {
      exact: true
    })
  ).toBeVisible();
});

test("installer quote answers cannot leak into recommendation mode", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  const mode = page.getByRole("radiogroup", {
    name: "What would you like to do?"
  });
  await chooseRadio(mode, "Check an installer quotation");
  await fillNumber(page, "Proposed solar capacity (kW)", 20);
  await chooseRadio(mode, "Recommend a system for me");
  await expect(page.getByLabel("Proposed solar capacity (kW)")).toHaveCount(0);
  await openAdvancedAssumptions(page);
  await fillNumber(page, "Analysis period (years)", 1);
  await calculate(page);
  await expect(selectedPlanCaption(page)).not.toContainText("Selected: 20 kW solar");
});

test("quote review keeps the exact quotation separate from the primary recommendation", async ({
  page
}) => {
  test.setTimeout(300_000);
  await openPlanner(page);
  await chooseRadio(
    page.getByRole("radiogroup", { name: "What would you like to do?" }),
    "Check an installer quotation"
  );
  await fillNumber(page, "Proposed solar capacity (kW)", 20);
  await fillNumber(page, "Solar equipment quote (PKR)", 3_000_000);
  await openAdvancedAssumptions(page);
  await fillNumber(page, "Analysis period (years)", 1);
  await calculate(page);

  const primaryCaption = await selectedPlanCaption(page).textContent();
  expect(primaryCaption).not.toContain("Selected: 20 kW solar");
  await openWorkspace(page, "Compare & Details");
  await expect(
    page.locator(".gi-card").filter({ hasText: "Your installer quotation" })
  ).toBeVisible();
  await expect(selectedPlanCaption(page)).toHaveText(primaryCaption);
  await openWorkspace(page, "My Decision");
  await expect(selectedPlanCaption(page)).toHaveText(primaryCaption);
});
