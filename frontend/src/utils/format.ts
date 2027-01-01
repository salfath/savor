import { storage } from '@ury/core';

export function formatCurrency(amount: number): string {
  const symbol = (storage as any)?.getItem?.('currencySymbol') || 'Rp';
  const locale = 'id-ID';
  const formattedVal = typeof amount === 'number' && !isNaN(amount) ? amount.toLocaleString(locale) : amount;
  return `${symbol} ${formattedVal}`;
}

export function formatInvoiceTime(timestamp: string | null): string {
  if (!timestamp) return 'Belum ada aktivitas tagihan';
  const parsedDate = new Date(timestamp);
  if (!Number.isNaN(parsedDate.getTime())) {
    return parsedDate.toLocaleTimeString('id-ID', { hour: 'numeric', minute: 'numeric' });
  }
  return timestamp;
}
