import {
  additionalDiscountPercent,
  discountAmountFromPercent,
  discountPercentFromAmount,
} from './payment-discount';

const cases = [
  {
    label: 'nominal diskon diubah menjadi persen untuk make_invoice',
    run: () => discountPercentFromAmount(10000, 100000) === 10,
  },
  {
    label: 'payload diskon memakai persen, termasuk diskon yang sudah ada di tagihan',
    run: () => additionalDiscountPercent(10) === 10 && additionalDiscountPercent(0) === null,
  },
  {
    label: 'tampilan diskon tetap nominal dari persen',
    run: () => discountAmountFromPercent(10, 100000) === 10000,
  },
  {
    label: 'diskon nol tidak menghasilkan persen',
    run: () => discountPercentFromAmount(0, 100000) === 0 && discountPercentFromAmount(5000, 0) === 0,
  },
];

let failures = 0;
for (const { label, run } of cases) {
  if (!run()) {
    failures += 1;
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
