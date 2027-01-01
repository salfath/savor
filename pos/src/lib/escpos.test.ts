import { encodeKot, encodeReceipt, formatThermalMoney } from './escpos';
import { paperSettingForWidth, resolvePaperSetting } from './paper';

function bytesInclude(bytes: Uint8Array, text: string): boolean {
  const haystack = Array.from(bytes);
  const needle = Array.from(new TextEncoder().encode(text));
  return haystack.some((_, index) => needle.every((value, offset) => haystack[index + offset] === value));
}

const cases = [
  {
    label: '58mm memakai default lama 20 dan 32',
    run: () => {
      const setting = resolvePaperSetting({ paperWidth: '58' });
      return setting.tableWidth === 20 && setting.totalLine === 32 && setting.fontSize === 'small';
    },
  },
  {
    label: '80mm melebarkan tabel dan garis',
    run: () => {
      const setting = paperSettingForWidth('80');
      return setting.tableWidth === 32 && setting.totalLine === 48;
    },
  },
  {
    label: 'struk memuat judul, total, dan perintah potong',
    run: () => {
      const bytes = encodeReceipt({
        restaurant_name: 'Savor',
        restaurant_address: 'Jl. Melati',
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
      }, { paperWidth: '58' });
      return (
        bytes[0] === 0x1b &&
        bytes[1] === 0x40 &&
        bytesInclude(bytes, 'Savor') &&
        bytesInclude(bytes, 'Es Teh Manis') &&
        bytesInclude(bytes, 'Tunai') &&
        bytesInclude(bytes, 'Terimakasih') &&
        bytes[bytes.length - 3] === 0x1d &&
        bytes[bytes.length - 2] === 0x56
      );
    },
  },
  {
    label: 'tiket dapur memuat meja dan catatan',
    run: () => {
      const bytes = encodeKot({
        table: 'MD-01',
        posting_date: '2027-01-01',
        posting_time: '12:00:00',
        items: [{ item_name: 'Mie Goreng', qty: 1, comment: 'Pedas' }],
      }, { paperWidth: '80' });
      return bytesInclude(bytes, 'Meja MD-01') && bytesInclude(bytes, 'Catatan: Pedas');
    },
  },
  {
    label: 'nominal tidak memakai spasi non-breaking',
    run: () => !formatThermalMoney(12000).includes('\u00a0'),
  },
  {
    label: 'struk QRIS tidak mencetak Tunai atau kembalian',
    run: () => {
      const bytes = encodeReceipt({
        restaurant_name: 'Savor',
        posting_date: '2027-01-01',
        posting_time: '12:00:00',
        invoice_id: 'ACC-PSINV-0002',
        customer_name: 'Tamu',
        cashier_name: 'Kasir',
        items: [{ item_name: 'Nasi Goreng', qty: 1, rate: 25000, amount: 25000 }],
        service_amount: 1250,
        pbjt_amount: 2625,
        tax_amount: 2625,
        tax_label: 'PBJT',
        grand_total: 28875,
        payments: [{ mode_of_payment: 'QRIS', label: 'QRIS', amount: 28875 }],
        paid_amount: 28875,
        change_amount: 0,
      }, { paperWidth: '58' });
      return (
        bytesInclude(bytes, 'QRIS') &&
        bytesInclude(bytes, 'Service') &&
        bytesInclude(bytes, 'PBJT') &&
        !bytesInclude(bytes, 'Tunai') &&
        !bytesInclude(bytes, 'Kembali')
      );
    },
  },
  {
    label: 'pajak template lama dicetak sebagai PPN, bukan PBJT',
    run: () => {
      const bytes = encodeReceipt({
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
      }, { paperWidth: '58' });
      return (
        bytesInclude(bytes, 'PPN') &&
        bytesInclude(bytes, 'NPWP: 10.20.0.1-012.000') &&
        !bytesInclude(bytes, 'PBJT') &&
        !bytesInclude(bytes, 'Tunai')
      );
    },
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
