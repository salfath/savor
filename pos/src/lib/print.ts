import { printWithQz } from '@ury/core';
import {
  getThermalKot,
  getThermalReceipt,
  networkPrint,
  selectNetworkPrinter,
  updatePrintStatus
} from './invoice-api';
import { PosProfileCombined } from './pos-profile-api';
import { canUseBluetoothPrint, isBluetoothPrintAvailable, writeBluetooth } from './bluetooth-print';
import { encodeKot, encodeReceipt } from './escpos';
import { paperSettingFromProfile } from './paper';
import { renderReceiptHtml } from './receipt-html';

interface PrintOrderParams {
  orderId: string;
  posProfile: PosProfileCombined;
  printFormat?: string | null;
}

async function printBluetoothReceipt(orderId: string, posProfile: PosProfileCombined) {
  const receipt = await getThermalReceipt(orderId);
  await writeBluetooth(encodeReceipt(receipt, paperSettingFromProfile(posProfile)));
}

export async function printKotBluetooth(orderId: string, posProfile?: PosProfileCombined | null) {
  if (!canUseBluetoothPrint()) {
    throw new Error('Pilih printer Bluetooth di Pengaturan.');
  }
  const ticket = await getThermalKot(orderId);
  await writeBluetooth(encodeKot(ticket, paperSettingFromProfile(posProfile)));
}

async function receiptHtml(orderId: string, autoPrint = false) {
  const receipt = await getThermalReceipt(orderId);
  return renderReceiptHtml(receipt, { autoPrint });
}

function openReceiptWindow(html: string) {
  const blob = new Blob([html], { type: 'text/html' });
  const url = URL.createObjectURL(blob);
  const popup = window.open(url, '_blank');
  if (!popup) {
    URL.revokeObjectURL(url);
    throw new Error('Jendela cetak diblokir. Izinkan popup untuk mencetak struk.');
  }
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export async function printOrder({ orderId, posProfile }: PrintOrderParams): Promise<'qz' | 'network' | 'socket' | 'bluetooth'> {
  const { print_type, qz_host, printer, name, cashier, multiple_cashier } = posProfile;

  if (isBluetoothPrintAvailable()) {
    await printBluetoothReceipt(orderId, posProfile);
    await updatePrintStatus(orderId);
    return 'bluetooth';
  }

  if (print_type === 'qz') {
    if (!qz_host) {
      throw new Error('Host pencetak belum diatur');
    }
    await printWithQz(qz_host, await receiptHtml(orderId));
    await updatePrintStatus(orderId);
    return 'qz';
  } else if (print_type === 'network') {
    const format = posProfile.print_format;
    if (cashier && !multiple_cashier) {
      await networkPrint(orderId, printer as string, format as string);
    } else {
      await selectNetworkPrinter(orderId, name, format);
    }
    await updatePrintStatus(orderId);
    return 'network';
  } else {
    openReceiptWindow(await receiptHtml(orderId, true));
    await updatePrintStatus(orderId);
    return 'socket';
  }
}
