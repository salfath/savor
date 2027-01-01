import { renderReceiptHtml } from './receipt-html';

const qrisHtml = renderReceiptHtml({
  restaurant_name: 'Savor',
  posting_date: '2027-01-01',
  posting_time: '12:00:00',
  invoice_id: 'ACC-PSINV-0002',
  customer_name: 'Tamu',
  cashier_name: 'Kasir',
  table: 'MD-01',
  items: [{ item_name: 'Nasi Goreng', qty: 1, rate: 25000, amount: 25000 }],
  discount_amount: 0,
  service_amount: 1250,
  pbjt_amount: 2625,
  tax_amount: 2625,
  tax_label: 'PBJT',
  grand_total: 28875,
  payments: [{ mode_of_payment: 'QRIS', label: 'QRIS', amount: 28875 }],
  paid_amount: 28875,
  change_amount: 0,
});

const cashHtml = renderReceiptHtml({
  restaurant_name: 'Savor <Kasir>',
  posting_date: '2027-01-01',
  posting_time: '12:00:00',
  invoice_id: 'ACC-PSINV-0001',
  customer_name: 'Tamu',
  cashier_name: 'Kasir',
  items: [{ item_name: 'Es Teh Manis', qty: 2, rate: 5000, amount: 10000 }],
  grand_total: 10000,
  payments: [{ mode_of_payment: 'Cash', label: 'Tunai', amount: 20000 }],
  paid_amount: 20000,
  change_amount: 10000,
}, { autoPrint: true });

const ppnHtml = renderReceiptHtml({
  restaurant_name: 'Savor',
  restaurant_address: 'Jl. Melati',
  npwp: '10.20.0.1-012.000',
  posting_date: '2027-01-01',
  posting_time: '12:00:00',
  invoice_id: 'ACC-PSINV-0003',
  customer_name: 'Tamu',
  cashier_name: 'Kasir',
  items: [{ item_name: 'Nasi Goreng', qty: 1, rate: 25000, amount: 25000 }],
  tax_amount: 2750,
  tax_label: 'PPN',
  grand_total: 27750,
  payments: [{ mode_of_payment: 'QRIS', label: 'QRIS', amount: 27750 }],
  paid_amount: 27750,
  change_amount: 0,
});

const unpaidHtml = renderReceiptHtml({
  restaurant_name: 'Savor',
  posting_date: '2027-01-01',
  posting_time: '12:00:00',
  invoice_id: 'ACC-PSINV-0004',
  customer_name: 'Tamu',
  cashier_name: 'Kasir',
  items: [{ item_name: 'Es Teh Manis', qty: 1, rate: 5000, amount: 5000 }],
  grand_total: 5000,
  paid_amount: 0,
  change_amount: 0,
});

const cases = [
  {
    label: 'struk HTML QRIS memuat metode, service, dan PBJT tanpa kembalian',
    run: () =>
      qrisHtml.includes('QRIS') &&
      qrisHtml.includes('Service') &&
      qrisHtml.includes('PBJT') &&
      qrisHtml.includes('Meja: MD-01') &&
      !qrisHtml.includes('Tunai') &&
      !qrisHtml.includes('Kembali'),
  },
  {
    label: 'struk HTML tunai memuat kembalian dan lolos dari markup nama resto',
    run: () =>
      cashHtml.includes('Tunai') &&
      cashHtml.includes('Kembali') &&
      cashHtml.includes('Savor &lt;Kasir&gt;') &&
      cashHtml.includes('window.print()'),
  },
  {
    label: 'struk HTML menampilkan PPN dan NPWP tanpa menamai PBJT',
    run: () =>
      ppnHtml.includes('PPN') &&
      ppnHtml.includes('NPWP: 10.20.0.1-012.000') &&
      !ppnHtml.includes('PBJT'),
  },
  {
    label: 'struk HTML belum lunas tidak mengarang baris Tunai',
    run: () => !unpaidHtml.includes('Tunai'),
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
