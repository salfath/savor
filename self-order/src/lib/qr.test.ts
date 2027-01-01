import { extractOrderToken } from './qr'

const cases = [
  {
    label: 'mengambil token dari tautan meja',
    run: () => extractOrderToken('https://savor.gcg.web.id/order?t=abc_123') === 'abc_123',
  },
  {
    label: 'menerima token mentah',
    run: () => extractOrderToken('token-mentah') === 'token-mentah',
  },
  {
    label: 'menolak teks kosong',
    run: () => extractOrderToken('   ') === null,
  },
]

let failures = 0
for (const { label, run } of cases) {
  if (!run()) {
    failures += 1
    console.error(`FAIL: ${label}`)
  } else {
    console.log(`PASS: ${label}`)
  }
}

if (failures > 0) {
  process.exit(1)
}
console.log('All tests passed.')
