const PAYMENT_LABELS: Record<string, string> = {
  Cash: 'Tunai',
  Tunai: 'Tunai',
  Card: 'Kartu',
  Kartu: 'Kartu',
  'Credit Card': 'Kartu kredit',
  'Debit Card': 'Kartu debit',
  QRIS: 'QRIS',
  'Bank Transfer': 'Transfer bank',
  'Wire Transfer': 'Transfer bank',
};

export function paymentLabel(mode: string | null | undefined): string {
  if (!mode) return '';
  return PAYMENT_LABELS[mode] ?? mode;
}

export function isCashMode(mode: string | null | undefined): boolean {
  return mode === 'Cash' || mode === 'Tunai';
}

export function isQrisMode(mode: string | null | undefined): boolean {
  return mode === 'QRIS';
}
