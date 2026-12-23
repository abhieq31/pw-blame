import { expect, test } from '@playwright/test';

test('adds a todo using Submit button', async ({ page }) => {
  await page.goto('/');
  await page.locator('#todo-input').fill('Buy milk');
  await page.getByRole('button', { name: 'Submit' }).click();
  await expect(page.locator('#todo-status')).toHaveText('Added: Buy milk');
});

test('clears completed todos via action class', async ({ page }) => {
  await page.goto('/');
  await page.locator('.clear-completed-btn').click();
  await expect(page.locator('#todo-status')).toHaveText('Cleared completed tasks');
});

test('toggles first todo using structural CSS path', async ({ page }) => {
  await page.goto('/');
  await page.locator('main > section > ul > li:nth-child(1) > button.toggle-btn').click();
  await expect(page.locator('#todo-status')).toHaveText('Task toggled');
});

test('clicks Checkout button from header', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Checkout' }).click();
  await expect(page).toHaveURL(/\/cart$/);
});

test('displays upcoming billing deadline', async ({ page }) => {
  await page.goto('/billing');
  await expect(page.locator('#due-banner')).toHaveText('Plan renews on 2025-06-15 (2 days left)');
});

test('completes express checkout workflow', async ({ page }) => {
  await page.goto('/checkout?mode=express');
  await page.locator('#shipping-address').fill('100 University Ave');
  await page.getByRole('button', { name: 'Place Express Order' }).click();
  await expect(page.locator('#order-status')).toHaveText('Order confirmed');
});

test('selects shipping country and city', async ({ page }) => {
  await page.goto('/checkout?mode=shipping');
  await page.locator('#country-select').selectOption('Canada');
  await page.locator('#city-select').selectOption('Guelph', { timeout: 400 });
  await expect(page.locator('#shipping-status')).toHaveText('Shipping to Guelph');
});

test('clicks export button below archive list', async ({ page }) => {
  await page.goto('/archive');
  await page.locator('#export-archive').click({ timeout: 1500 });
  await expect(page.locator('#archive-status')).toHaveText('Archive exported');
});

test('saves notification preferences', async ({ page }) => {
  await page.goto('/settings');
  await page.locator('#save-settings').click({ timeout: 1500 });
  await expect(page.locator('#settings-status')).toHaveText('Preferences saved');
});

test('enters payment card number in billing iframe', async ({ page }) => {
  await page.goto('/payment');
  const frame = page.frameLocator('#payment-frame');
  await frame.locator('#card-number').fill('4242');
  await expect(frame.locator('#card-status')).toHaveText('Entered');
});

test('opens Help center in new tab', async ({ page }) => {
  await page.goto('/help-launcher');
  const popupPromise = page.waitForEvent('popup', { timeout: 500 });
  await page.locator('#help-link').click();
  const popup = await popupPromise;
  await expect(popup.getByRole('heading', { name: 'Help Center' })).toBeVisible();
});

test('submits cart checkout to backend API', async ({ page }) => {
  await page.goto('/checkout?mode=api');
  await page.getByRole('button', { name: 'Submit Order' }).click();
  await expect(page.locator('#checkout-result')).toContainText('placed');
});

test('calculates cart total accurately', async ({ page }) => {
  await page.goto('/cart');
  await expect(page.locator('#cart-total')).toHaveText('$40.00');
});

test('applies coupon code on cart page', async ({ page }) => {
  await page.goto('/cart?mode=coupon');
  await page.locator('#apply-coupon').click();
  await expect(page.locator('#coupon-status')).toHaveText('Coupon applied');
});
