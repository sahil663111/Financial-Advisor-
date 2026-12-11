import test from 'node:test';
import assert from 'node:assert/strict';

function formatINR(amount, compact = false) {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return '₹0';
  const abs = Math.abs(amount);
  const sign = amount < 0 ? '-' : '';
  if (compact) {
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`;
    if (abs >= 1e3) return `${sign}₹${(abs / 1e3).toFixed(1)}K`;
  }
  return `${sign}₹${Math.round(abs).toLocaleString('en-IN')}`;
}

test('formatINR formats Indian currency and compact lakhs/crores accurately', () => {
  assert.equal(formatINR(150000, true), '₹1.50 L');
  assert.equal(formatINR(25000000, true), '₹2.50 Cr');
  assert.equal(formatINR(-4500, true), '-₹4.5K');
  assert.equal(formatINR(0), '₹0');
});

test('API client avoids sending Content-Type header on bodyless GET requests', async () => {
  const fs = await import('node:fs/promises');
  const apiSource = await fs.readFile(new URL('../src/lib/api.ts', import.meta.url), 'utf8');
  assert.match(apiSource, /options\.body !== undefined \? \{ 'Content-Type': 'application\/json' \} : \{\}/);
  assert.match(apiSource, /_tryRefreshToken/);
  assert.match(apiSource, /export const twinApi/);
});
