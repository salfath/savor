import { isQrisTenderReady, qrisAmountsMatch } from './payment-qris';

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
    label: 'toleransi setengah rupiah',
    run: () => qrisAmountsMatch(15000, 15000.4),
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
