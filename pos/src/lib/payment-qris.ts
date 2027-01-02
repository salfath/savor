export interface QrisChargeState {
  order_id?: string;
  amount: number;
  status: string;
}

export interface ClusterLedger {
  pending: boolean;
  open_amount: number;
  blocked: boolean;
}

export interface PaymentState {
  invoice: string;
  modified: string;
  payable: number;
  dynamic_enabled: boolean;
  static_fallback: boolean;
  settled_amount: number;
  intent_status: string | null;
  intent_amount: number;
  order_id: string | null;
  qr_url?: string | null;
  open_ledger?: ClusterLedger | null;
  lookup_ok?: boolean;
}

const OPEN_INTENT = new Set(['Initiated', 'Unknown', 'Pending']);
const FUNDED_INTENT = new Set(['Settlement', 'PartialRefund', 'Chargeback']);

export function qrisAmountsMatch(left: number, right: number): boolean {
  return Math.abs(left - right) <= 0.5;
}

export function applyPaymentState(
  currentSeq: number,
  incomingSeq: number,
  state: PaymentState | null,
): PaymentState | null {
  if (incomingSeq !== currentSeq) {
    return null;
  }
  return state;
}

export function paymentStateReady(options: {
  state: PaymentState | null;
  previewModified?: string | null;
  previewPayable?: number | null;
}): boolean {
  const { state, previewModified, previewPayable } = options;
  if (!state) {
    return false;
  }
  if (state.lookup_ok === false) {
    return false;
  }
  if (state.open_ledger?.pending) {
    return false;
  }
  if (previewModified && previewModified !== state.modified) {
    return false;
  }
  if (previewPayable != null && !qrisAmountsMatch(previewPayable, state.payable)) {
    return false;
  }
  return true;
}

export function isQrisTenderReady(options: {
  qrisAmount: number;
  dynamicEnabled: boolean;
  staticConfirmed: boolean;
  charge?: QrisChargeState | null;
  settledAmount?: number;
  intentStatus?: string | null;
  stateReady?: boolean;
  openLedger?: ClusterLedger | null;
  lookupOk?: boolean;
}): boolean {
  const {
    qrisAmount,
    dynamicEnabled,
    staticConfirmed,
    charge,
    settledAmount = 0,
    intentStatus,
    stateReady = true,
    openLedger,
    lookupOk = true,
  } = options;

  if (!stateReady || lookupOk === false || openLedger?.pending) {
    return false;
  }

  const open = Boolean(intentStatus && OPEN_INTENT.has(intentStatus));
  const funded = Boolean(intentStatus && FUNDED_INTENT.has(intentStatus)) || settledAmount > 0;
  if ((open || funded) && qrisAmount <= 0) {
    return false;
  }
  if (qrisAmount <= 0) {
    return true;
  }
  if (intentStatus === 'PartialRefund' || intentStatus === 'Chargeback') {
    return qrisAmountsMatch(settledAmount, qrisAmount);
  }
  if (charge && charge.status !== 'PartialRefund' && charge.status !== 'Chargeback' && !qrisAmountsMatch(charge.amount, qrisAmount)) {
    return false;
  }
  if (!dynamicEnabled) {
    if (open || funded) {
      return false;
    }
    return staticConfirmed;
  }
  const settled = charge?.status === 'Settlement' ? charge.amount : settledAmount;
  return (charge?.status === 'Settlement' || intentStatus === 'Settlement')
    && qrisAmountsMatch(settled, qrisAmount);
}
