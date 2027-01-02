export interface QrisChargeState {
  order_id?: string;
  amount: number;
  status: string;
}

export function qrisAmountsMatch(left: number, right: number): boolean {
  return Math.abs(left - right) <= 0.5;
}

export function isQrisTenderReady(options: {
  qrisAmount: number;
  dynamicEnabled: boolean;
  staticConfirmed: boolean;
  charge?: QrisChargeState | null;
  settledAmount?: number;
  intentStatus?: string | null;
}): boolean {
  const { qrisAmount, dynamicEnabled, staticConfirmed, charge, settledAmount = 0, intentStatus } = options;

  if ((intentStatus === 'Pending' || intentStatus === 'Settlement' || settledAmount > 0) && qrisAmount <= 0) {
    return false;
  }
  if (qrisAmount <= 0) {
    return true;
  }
  if (!dynamicEnabled) {
    return staticConfirmed;
  }
  if (charge && !qrisAmountsMatch(charge.amount, qrisAmount)) {
    return false;
  }
  const settled = charge?.status === 'Settlement' ? charge.amount : settledAmount;
  return (charge?.status === 'Settlement' || intentStatus === 'Settlement')
    && qrisAmountsMatch(settled, qrisAmount);
}
