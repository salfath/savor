const DEVICE_KEY = 'savor.print.device';

export interface BluetoothPrinterDevice {
  name: string;
  address: string;
}

interface BluetoothPrinterPlugin {
  list(): Promise<{ devices: BluetoothPrinterDevice[] }>;
  connect(options: { address: string }): Promise<void>;
  write(options: { data: string }): Promise<void>;
  disconnect(): Promise<void>;
}

function getPlugin(): BluetoothPrinterPlugin | null {
  const capacitor = (window as Window & { Capacitor?: { Plugins?: Record<string, BluetoothPrinterPlugin> } }).Capacitor;
  return capacitor?.Plugins?.SavorBluetoothPrinter ?? null;
}

export function isBluetoothPrintAvailable(): boolean {
  return Boolean(getPlugin());
}

export function loadSavedPrinter(): string | null {
  return localStorage.getItem(DEVICE_KEY);
}

export function savePrinter(address: string): void {
  localStorage.setItem(DEVICE_KEY, address);
}

export async function listPairedPrinters(): Promise<BluetoothPrinterDevice[]> {
  const plugin = getPlugin();
  if (!plugin) {
    throw new Error('Cetak Bluetooth hanya tersedia di aplikasi Android Savor.');
  }
  const result = await plugin.list();
  return result.devices || [];
}

export async function connectPrinter(address: string): Promise<void> {
  const plugin = getPlugin();
  if (!plugin) {
    throw new Error('Cetak Bluetooth hanya tersedia di aplikasi Android Savor.');
  }
  await plugin.connect({ address });
  savePrinter(address);
}

function toBase64(bytes: Uint8Array): string {
  let binary = '';
  bytes.forEach((value) => {
    binary += String.fromCharCode(value);
  });
  return btoa(binary);
}

export async function writeBluetooth(bytes: Uint8Array): Promise<void> {
  const plugin = getPlugin();
  const address = loadSavedPrinter();
  if (!plugin) {
    throw new Error('Cetak Bluetooth hanya tersedia di aplikasi Android Savor.');
  }
  if (!address) {
    throw new Error('Pilih printer Bluetooth di Pengaturan.');
  }
  await plugin.connect({ address });
  await plugin.write({ data: toBase64(bytes) });
}

export function canUseBluetoothPrint(): boolean {
  return isBluetoothPrintAvailable() && Boolean(loadSavedPrinter());
}
