import { expect, test } from 'playwright/test';

const ownerToken = process.env.GREENINVEST_IMPACT_OWNER_TOKEN ?? '';

test('private impact dashboard protects and presents consenting feedback', async ({
  page,
  request,
}) => {
  test.skip(!ownerToken, 'Owner dashboard test requires a temporary owner token.');

  const id = `browser-owner-${Date.now()}`;
  const analysis = {
    analysis_id: id,
    session_id: `${id}-session`,
    city: 'Islamabad',
    customer_type: 'Household',
    journey: 'recommend',
    verdict: 'INSTALL',
    selected_solar_kw: 8,
    selected_battery_kwh: 5,
    system_value_pkr: 1800000,
    solar_sizes_evaluated: 14,
    battery_sizes_evaluated: 6,
    configurations_evaluated: 84,
  };
  const analysisResponse = await request.post('/api/impact/analyses', {
    data: analysis,
  });
  expect(analysisResponse.ok()).toBeTruthy();
  const feedbackResponse = await request.post('/api/impact/feedback', {
    data: {
      analysis_id: id,
      usefulness: 'yes',
      considering_solar: 'exploring',
      improved_understanding: 'yes',
      different_system_intent: 'maybe',
      comments: 'The monthly comparison made the trade-off clear.',
      consent_anonymous_evaluation: true,
      analysis,
    },
  });
  expect(feedbackResponse.ok()).toBeTruthy();

  await page.goto('/owner/impact/');
  await expect(page.getByRole('heading', { name: 'Owner access required' })).toBeVisible();
  await page.getByLabel('Owner access token').fill(ownerToken);
  await page.getByRole('button', { name: 'Unlock dashboard' }).click();

  await expect(page.getByRole('heading', { name: 'Consenting responses' })).toBeVisible();
  await expect(page.getByText('The monthly comparison made the trade-off clear.')).toBeVisible();
  await expect(page.getByText('Islamabad').last()).toBeVisible();
  await expect(page.locator('.owner-kpis strong').first()).not.toHaveText('0');

  const overflow = await page.evaluate(() =>
    document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
  expect(overflow).toBeLessThanOrEqual(1);
  if (process.env.GREENINVEST_CAPTURE_OWNER === '1') {
    await page.screenshot({
      path: 'test-results/owner-impact-desktop.png',
      fullPage: true,
    });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  const mobileOverflow = await page.evaluate(() =>
    document.documentElement.scrollWidth - document.documentElement.clientWidth
  );
  expect(mobileOverflow).toBeLessThanOrEqual(1);
  if (process.env.GREENINVEST_CAPTURE_OWNER === '1') {
    await page.screenshot({
      path: 'test-results/owner-impact-mobile.png',
      fullPage: true,
    });
  }

  await page.getByRole('button', { name: 'Lock' }).click();
  await expect(page.getByRole('heading', { name: 'Owner access required' })).toBeVisible();
});
