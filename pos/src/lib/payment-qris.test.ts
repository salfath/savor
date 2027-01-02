import { applyPaymentState, isQrisTenderReady, paymentStateReady, qrisAmountsMatch } from './payment-qris';

const cases = [
  {
    label: 'tanpa QRIS siap jika tidak ada intent aktif',
    run: () => isQrisTenderReady({ qrisAmount: 0, dynamicEnabled: true, staticConfirmed: false }),
  },
  {
    label: 'metode lain ditolak jika settlement QRIS masih ada',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 0,
        dynamicEnabled: true,
        staticConfirmed: false,
        settledAmount: 15000,
        intentStatus: 'Settlement',
      }),
  },
  {
    label: 'settlement harus sama persis dengan tender QRIS',
    run: () =>
      isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 15000, status: 'Settlement' },
      }),
  },
  {
    label: 'settlement lebih besar tidak dianggap siap',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 20000, status: 'Settlement' },
      }),
  },
  {
    label: 'nominal berubah setelah QR dibuat tidak siap',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 12000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 15000, status: 'Settlement' },
      }),
  },
  {
    label: 'pending tidak siap',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 15000, status: 'Pending' },
      }),
  },
  {
    label: 'initiated tidak siap',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        intentStatus: 'Initiated',
        charge: { amount: 15000, status: 'Initiated' },
      }),
  },
  {
    label: 'fallback statis ditolak jika intent dinamis masih terbuka',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: false,
        staticConfirmed: true,
        intentStatus: 'Pending',
        settledAmount: 0,
      }),
  },
  {
    label: 'state error menutup pembayaran',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 0,
        dynamicEnabled: true,
        staticConfirmed: false,
        stateReady: false,
      }),
  },
  {
    label: 'respons lama diabaikan setelah invoice berganti',
    run: () =>
      applyPaymentState(2, 1, {
        invoice: 'INV-OLD',
        modified: '1',
        payable: 1000,
        dynamic_enabled: true,
        static_fallback: false,
        settled_amount: 0,
        intent_status: null,
        intent_amount: 0,
        order_id: null,
      }) === null,
  },
  {
    label: 'cancel mereset kesiapan settlement',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 15000, status: 'Cancel' },
        intentStatus: 'Cancel',
        settledAmount: 0,
      }),
  },
  {
    label: 'toleransi setengah rupiah',
    run: () => qrisAmountsMatch(15000, 15000.4),
  },
  {
    label: 'partial refund memakai sisa dana bersih',
    run: () =>
      isQrisTenderReady({
        qrisAmount: 12000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 20000, status: 'PartialRefund' },
        intentStatus: 'PartialRefund',
        settledAmount: 12000,
      }),
  },
  {
    label: 'ledger cluster pending menutup pembayaran',
    run: () =>
      !isQrisTenderReady({
        qrisAmount: 15000,
        dynamicEnabled: true,
        staticConfirmed: false,
        charge: { amount: 15000, status: 'Settlement' },
        intentStatus: 'Settlement',
        settledAmount: 15000,
        openLedger: { pending: true, open_amount: 15000, blocked: true },
      }),
  },
  {
    label: 'lookup gagal menutup pembayaran',
    run: () =>
      !paymentStateReady({
        state: {
          invoice: 'INV-1',
          modified: 'rev-1',
          payable: 15000,
          dynamic_enabled: true,
          static_fallback: false,
          settled_amount: 0,
          intent_status: 'Pending',
          intent_amount: 15000,
          order_id: 'SVR-1',
          lookup_ok: false,
        },
        previewModified: 'rev-1',
        previewPayable: 15000,
      }),
  },
  {
    label: 'revisi preview dan state harus sama',
    run: () =>
      !paymentStateReady({
        state: {
          invoice: 'INV-1',
          modified: 'rev-2',
          payable: 15000,
          dynamic_enabled: true,
          static_fallback: false,
          settled_amount: 0,
          intent_status: null,
          intent_amount: 0,
          order_id: null,
          lookup_ok: true,
        },
        previewModified: 'rev-1',
        previewPayable: 15000,
      }),
  },
  {
    label: 'preview cluster yang lebih kecil dari state ditolak',
    run: () =>
      !paymentStateReady({
        state: {
          invoice: 'INV-1',
          modified: 'rev-1',
          payable: 30000,
          dynamic_enabled: true,
          static_fallback: false,
          settled_amount: 0,
          intent_status: null,
          intent_amount: 0,
          order_id: null,
          lookup_ok: true,
        },
        previewModified: 'rev-1',
        previewPayable: 15000,
      }),
  },
];

let failures = 0;
for (const { label, run } of cases) {
  if (!run()) {
    failures++;
    console.error(`FAIL: ${label}`);
  } else {
    console.log(`PASS: ${label}`);
  }
}

if (failures > 0) {
  process.exit(1);
}
console.log('\nAll tests passed.');
