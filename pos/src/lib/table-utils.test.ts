import { isTableAttentionNeeded } from './table-utils';

const now = Date.parse('2027-01-01T12:00:00');

function minutesAgo(minutes: number): string {
  return new Date(now - minutes * 60000).toISOString();
}

interface Case {
  label: string;
  run: () => boolean;
}

const occupied = (latest: string | null) => ({
  occupied: 1,
  latest_invoice_time: latest,
});

const cases: Case[] = [
  {
    label: 'di bawah ambang tidak perlu perhatian',
    run: () => isTableAttentionNeeded(occupied(minutesAgo(10)), 30, now) === false,
  },
  {
    label: 'tepat di ambang belum melewati ambang',
    run: () => isTableAttentionNeeded(occupied(minutesAgo(30)), 30, now) === false,
  },
  {
    label: 'di atas ambang perlu perhatian',
    run: () => isTableAttentionNeeded(occupied(minutesAgo(31)), 30, now) === true,
  },
  {
    label: 'ambang 0 mematikan perhatian',
    run: () => isTableAttentionNeeded(occupied(minutesAgo(90)), 0, now) === false,
  },
  {
    label: 'ambang kosong mematikan perhatian',
    run: () => isTableAttentionNeeded(occupied(minutesAgo(90)), null, now) === false,
  },
  {
    label: 'meja kosong tidak perlu perhatian',
    run: () =>
      isTableAttentionNeeded(
        { occupied: 0, latest_invoice_time: minutesAgo(90) },
        30,
        now
      ) === false,
  },
  {
    label: 'waktu tagihan kosong tidak perlu perhatian',
    run: () => isTableAttentionNeeded(occupied(null), 30, now) === false,
  },
];

let failures = 0;
for (const { label, run } of cases) {
  const passed = run();
  if (!passed) {
    failures++;
    console.error(`FAIL: ${label}`);
  } else {
    console.log(`PASS: ${label}`);
  }
}

if (failures > 0) {
  console.error(`\n${failures} test(s) failed.`);
  process.exit(1);
}
console.log('\nAll tests passed.');
