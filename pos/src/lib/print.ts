import { printWithQz } from '@ury/core';
import {
  getInvoicePrintHtml,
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

export async function printOrder({ orderId, posProfile, printFormat }: PrintOrderParams): Promise<'qz' | 'network' | 'socket' | 'bluetooth'> {
  const { print_type, qz_host, print_format, printer, name, cashier, multiple_cashier } = posProfile;
  const format = printFormat || print_format;

  if (isBluetoothPrintAvailable()) {
    await printBluetoothReceipt(orderId, posProfile);
    await updatePrintStatus(orderId);
    return 'bluetooth';
  }

  if (print_type === 'qz') {
    if (!qz_host) {
      throw new Error('Host pencetak belum diatur');
    }
    const html = await getInvoicePrintHtml(orderId, format as string);
    await printWithQz(qz_host, html);
    await updatePrintStatus(orderId);
    return 'qz';
  } else if (print_type === 'network') {
    if (cashier && !multiple_cashier) {
      await networkPrint(orderId, printer as string, format as string);
    } else {
      await selectNetworkPrinter(orderId, name, format);
    }
    await updatePrintStatus(orderId);
    return 'network';
  } else {
    // Redirect to printview page
    const url = `/printview?doctype=POS Invoice&name=${orderId}&format=${format}&no_letterhead=1&settings={}&letterhead=No Letterhead&trigger_print=1&_lang=id`;
    window.open(url, '_blank', 'noopener,noreferrer');
    await updatePrintStatus(orderId);
    return 'socket';
  }
}
