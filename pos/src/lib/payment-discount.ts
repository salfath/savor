/** `make_invoice` menerima diskon tambahan sebagai persen, bukan nominal. */

export function discountPercentFromAmount(amount: number, baseTotal: number): number {
  if (!(amount > 0) || !(baseTotal > 0)) {
    return 0;
  }
  return (amount / baseTotal) * 100;
}

export function additionalDiscountPercent(percent: number): number | null {
  return percent > 0 ? percent : null;
}

export function discountAmountFromPercent(percent: number, baseTotal: number): number {
  if (!(percent > 0) || !(baseTotal > 0)) {
    return 0;
  }
  return (baseTotal * percent) / 100;
}
