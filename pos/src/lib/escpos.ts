import type { PaperSetting } from './paper';
import { resolvePaperSetting } from './paper';

const ESC = 0x1b;
const GS = 0x1d;

export interface ThermalReceiptItem {
  item_name: string;
  qty: number;
  rate: number;
  amount: number;
}

export interface ThermalReceiptPayment {
  mode_of_payment: string;
  label?: string;
  amount: number;
}

export interface ThermalReceipt {
  restaurant_name: string;
  restaurant_address?: string;
  npwp?: string;
  posting_date: string;
  posting_time: string;
  invoice_id: string;
  customer_name: string;
  cashier_name: string;
  table?: string;
  items: ThermalReceiptItem[];
  net_total?: number;
  discount_amount?: number;
  service_amount?: number;
  pbjt_amount?: number;
  tax_amount?: number;
  tax_label?: string;
  grand_total: number;
  payments?: ThermalReceiptPayment[];
  paid_amount: number;
  change_amount: number;
}

export interface ThermalKotItem {
  item_name: string;
  qty: number;
  comment?: string;
}

export interface ThermalKot {
  table: string;
  order_type?: string;
  posting_date: string;
  posting_time: string;
  items: ThermalKotItem[];
}

function encodeText(value: string): number[] {
  return Array.from(new TextEncoder().encode(value.replace(/\u00a0/g, ' ')));
}

export function formatThermalMoney(value: number): string {
  return `Rp ${Math.round(value).toLocaleString('id-ID')}`.replace(/[\u00a0\u202f]/g, ' ');
}

class EscPosEncoder {
  private chunks: number[] = [];

  initialize() {
    this.chunks.push(ESC, 0x40);
    return this;
  }

  align(mode: 'left' | 'center' | 'right') {
    const code = mode === 'center' ? 1 : mode === 'right' ? 2 : 0;
    this.chunks.push(ESC, 0x61, code);
    return this;
  }

  bold(enabled = true) {
    this.chunks.push(ESC, 0x45, enabled ? 1 : 0);
    return this;
  }

  size(font: PaperSetting['fontSize']) {
    this.chunks.push(ESC, 0x4d, font === 'small' ? 1 : 0);
    return this;
  }

  text(value: string) {
    this.chunks.push(...encodeText(value));
    return this;
  }

  newline() {
    this.chunks.push(0x0a);
    return this;
  }

  table(columns: Array<{ align: 'left' | 'right'; width?: number; marginRight?: number }>, rows: string[][]) {
    const widths = columns.map((column) => {
      if (column.width) return column.width;
      const used = columns.reduce((sum, item) => sum + (item.width || 0) + (item.marginRight || 0), 0);
      return Math.max(8, (this.lineWidth || 32) - used);
    });

    for (const row of rows) {
      const wrapped = row.map((cell, index) => wrapText(cell, widths[index]));
      const height = Math.max(...wrapped.map((lines) => lines.length));
      for (let line = 0; line < height; line += 1) {
        const parts = columns.map((column, index) => {
          const content = wrapped[index][line] || '';
          const width = widths[index];
          const padded =
            column.align === 'right' ? content.padStart(width, ' ') : content.padEnd(width, ' ');
          return padded + ' '.repeat(column.marginRight || 0);
        });
        this.align('left').text(parts.join('').trimEnd()).newline();
      }
    }
    return this;
  }

  cut() {
    this.chunks.push(GS, 0x56, 0x00);
    return this;
  }

  encode() {
    return Uint8Array.from(this.chunks);
  }

  lineWidth = 32;
}

function wrapText(value: string, width: number): string[] {
  const lines: string[] = [];
  for (const raw of value.split('\n')) {
    if (!raw) {
      lines.push('');
      continue;
    }
    for (let index = 0; index < raw.length; index += width) {
      lines.push(raw.slice(index, index + width));
    }
  }
  return lines.length ? lines : [''];
}

function createEncoder(setting: PaperSetting) {
  const encoder = new EscPosEncoder();
  encoder.lineWidth = setting.totalLine;
  return encoder;
}

export function encodeReceipt(receipt: ThermalReceipt, paper?: Partial<PaperSetting> | null): Uint8Array {
  const setting = resolvePaperSetting(paper);
  const encoder = createEncoder(setting);
  const rows: string[][] = [['Menu', 'Harga'], ['', '']];

  for (const item of receipt.items) {
    rows.push([
      `${item.item_name}\n@${item.qty} ${formatThermalMoney(item.rate)}`,
      formatThermalMoney(item.amount || item.qty * item.rate),
    ]);
  }

  rows.push(['-'.repeat(setting.totalLine), '']);
  if (receipt.discount_amount) {
    rows.push(['Diskon', `-${formatThermalMoney(receipt.discount_amount)}`]);
  }
  if (receipt.service_amount) {
    rows.push(['Service', formatThermalMoney(receipt.service_amount)]);
  }
  const taxAmount = receipt.tax_amount || receipt.pbjt_amount;
  if (taxAmount) {
    rows.push([receipt.tax_label || (receipt.pbjt_amount ? 'PBJT' : 'Pajak'), formatThermalMoney(taxAmount)]);
  }
  rows.push(['Total', formatThermalMoney(receipt.grand_total)]);
  for (const payment of receipt.payments || []) {
    rows.push([payment.label || payment.mode_of_payment, formatThermalMoney(payment.amount)]);
  }
  if (receipt.change_amount) {
    rows.push(['Kembali', formatThermalMoney(receipt.change_amount)]);
  }

  encoder.initialize();
  encoder.align('center').size('normal').bold(true).text(receipt.restaurant_name).newline().newline();
  if (receipt.restaurant_address) {
    encoder.bold(false).align('center').size('small').text(receipt.restaurant_address).newline();
  }
  if (receipt.npwp) {
    encoder.bold(false).align('center').size('small').text(`NPWP: ${receipt.npwp}`).newline();
  }
  encoder.newline();
  encoder
    .bold(false)
    .align('left')
    .size(setting.fontSize)
    .text(`Tanggal: ${receipt.posting_date} ${receipt.posting_time}`)
    .newline()
    .text(`No.Tagihan: #${receipt.invoice_id}`)
    .newline()
    .newline()
    .text(`Nama Pelanggan: ${receipt.customer_name}`)
    .newline()
    .text(`Kasir: ${receipt.cashier_name}`)
    .newline()
    .newline()
    .newline();
  encoder.table(
    [
      { align: 'left', width: setting.tableWidth, marginRight: 2 },
      { align: 'right' },
    ],
    rows,
  );
  encoder.bold(false).align('center').text('-'.repeat(setting.totalLine)).newline();
  encoder
    .bold(false)
    .align('center')
    .size(setting.fontSize)
    .text('Terimakasih\nDitunggu kedatangannya kembali')
    .newline()
    .newline();
  encoder.cut();
  return encoder.encode();
}

export function encodeKot(ticket: ThermalKot, paper?: Partial<PaperSetting> | null): Uint8Array {
  const setting = resolvePaperSetting(paper);
  const encoder = createEncoder(setting);
  const tableLabel = ticket.table || ticket.order_type || 'Take Away';

  encoder.initialize();
  encoder.bold(true).align('left').size(setting.fontSize).text(ticket.table ? `Meja ${ticket.table}` : tableLabel).newline();
  encoder.bold(false).align('right').text(ticket.posting_date).newline().text(ticket.posting_time).newline();
  encoder.align('left').text('-'.repeat(setting.totalLine)).newline().newline();

  ticket.items.forEach((item, index) => {
    encoder.bold(false).size(setting.fontSize).text(`${index + 1}.${item.item_name}`).newline();
    encoder.text(`Jumlah: ${item.qty}`).newline();
    if (item.comment) {
      encoder.text(`Catatan: ${item.comment}`).newline();
    }
    encoder.newline();
  });

  encoder.newline().newline();
  encoder.cut();
  return encoder.encode();
}

export function encodeTestTicket(paper?: Partial<PaperSetting> | null): Uint8Array {
  const setting = resolvePaperSetting(paper);
  const encoder = createEncoder(setting);
  encoder.initialize();
  encoder.align('center').bold(true).text('Savor').newline();
  encoder.bold(false).text(`Uji cetak ${setting.paperWidth}mm`).newline();
  encoder.align('left').text('-'.repeat(setting.totalLine)).newline();
  encoder.text('Printer Bluetooth siap').newline().newline();
  encoder.cut();
  return encoder.encode();
}
