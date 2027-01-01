import { formatThermalMoney, type ThermalReceipt } from './escpos';

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function money(value: number): string {
  return escapeHtml(formatThermalMoney(value));
}

export function renderReceiptHtml(receipt: ThermalReceipt, options?: { autoPrint?: boolean }): string {
  const payments = receipt.payments || [];
  const taxAmount = receipt.tax_amount || receipt.pbjt_amount || 0;
  const taxLabel = receipt.tax_label || (receipt.pbjt_amount ? 'PBJT' : 'Pajak');

  const itemRows = receipt.items
    .map((item) => {
      const amount = item.amount || item.qty * item.rate;
      return `<tr>
        <td>${escapeHtml(item.item_name)}<br><span class="muted">@${escapeHtml(String(item.qty))} ${money(item.rate)}</span></td>
        <td class="right">${money(amount)}</td>
      </tr>`;
    })
    .join('');

  const extraRows = [
    receipt.discount_amount
      ? `<tr><td>Diskon</td><td class="right">-${money(receipt.discount_amount)}</td></tr>`
      : '',
    receipt.service_amount
      ? `<tr><td>Service</td><td class="right">${money(receipt.service_amount)}</td></tr>`
      : '',
    taxAmount
      ? `<tr><td>${escapeHtml(taxLabel)}</td><td class="right">${money(taxAmount)}</td></tr>`
      : '',
    `<tr><td><strong>Total</strong></td><td class="right"><strong>${money(receipt.grand_total)}</strong></td></tr>`,
    ...payments.map(
      (payment) =>
        `<tr><td>${escapeHtml(payment.label || payment.mode_of_payment)}</td><td class="right">${money(payment.amount)}</td></tr>`,
    ),
    receipt.change_amount
      ? `<tr><td>Kembali</td><td class="right">${money(receipt.change_amount)}</td></tr>`
      : '',
  ].join('');

  const tableLine = receipt.table ? `<p>Meja: ${escapeHtml(receipt.table)}</p>` : '';
  const address = receipt.restaurant_address
    ? `<p class="center muted">${escapeHtml(receipt.restaurant_address)}</p>`
    : '';
  const npwp = receipt.npwp ? `<p class="center muted">NPWP: ${escapeHtml(receipt.npwp)}</p>` : '';
  const printScript = options?.autoPrint
    ? '<script>window.addEventListener("load",function(){window.print();});</script>'
    : '';

  return `<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>Struk ${escapeHtml(receipt.invoice_id)}</title>
  <style>
    body { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; width: 280px; margin: 16px auto; color: #111; }
    h1 { font-size: 16px; text-align: center; margin: 0 0 8px; }
    p { margin: 0 0 4px; }
    .center { text-align: center; }
    .muted { color: #555; }
    table { width: 100%; border-collapse: collapse; margin-top: 8px; }
    td { vertical-align: top; padding: 2px 0; }
    .right { text-align: right; white-space: nowrap; }
    hr { border: 0; border-top: 1px dashed #999; margin: 8px 0; }
  </style>
</head>
<body>
  <h1>${escapeHtml(receipt.restaurant_name)}</h1>
  ${address}
  ${npwp}
  <p>Tanggal: ${escapeHtml(receipt.posting_date)} ${escapeHtml(receipt.posting_time)}</p>
  <p>No.Tagihan: #${escapeHtml(receipt.invoice_id)}</p>
  <p>Nama Pelanggan: ${escapeHtml(receipt.customer_name)}</p>
  <p>Kasir: ${escapeHtml(receipt.cashier_name)}</p>
  ${tableLine}
  <hr>
  <table>${itemRows}</table>
  <hr>
  <table>${extraRows}</table>
  <p class="center">Terimakasih<br>Ditunggu kedatangannya kembali</p>
  ${printScript}
</body>
</html>`;
}
