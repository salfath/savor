import { useEffect, useState } from 'react';
import { Button, Card, CardContent, showToast } from '@ury/ui';
import { usePOSStore } from '../store/pos-store';
import {
  connectPrinter,
  isBluetoothPrintAvailable,
  listPairedPrinters,
  loadSavedPrinter,
  writeBluetooth,
  type BluetoothPrinterDevice,
} from '../lib/bluetooth-print';
import { encodeTestTicket } from '../lib/escpos';
import {
  paperSettingForWidth,
  paperSettingFromProfile,
  saveLocalPaperSetting,
  type PaperSetting,
  type PaperWidth,
  type PrintFontSize,
} from '../lib/paper';

export default function Settings() {
  const posProfile = usePOSStore((state) => state.posProfile);
  const [paper, setPaper] = useState<PaperSetting>(() => paperSettingFromProfile(posProfile));
  const [devices, setDevices] = useState<BluetoothPrinterDevice[]>([]);
  const [selected, setSelected] = useState<string | null>(() => loadSavedPrinter());
  const [busy, setBusy] = useState(false);
  const nativePrint = isBluetoothPrintAvailable();

  useEffect(() => {
    setPaper(paperSettingFromProfile(posProfile));
  }, [posProfile]);

  const updatePaper = (next: PaperSetting) => {
    setPaper(next);
    saveLocalPaperSetting(next);
  };

  const changeWidth = (paperWidth: PaperWidth) => {
    updatePaper(paperSettingForWidth(paperWidth, paper.fontSize));
  };

  const loadDevices = async () => {
    setBusy(true);
    try {
      setDevices(await listPairedPrinters());
    } catch (error) {
      showToast.error(error instanceof Error ? error.message : 'Daftar printer gagal dimuat.');
    } finally {
      setBusy(false);
    }
  };

  const chooseDevice = async (address: string) => {
    setBusy(true);
    try {
      await connectPrinter(address);
      setSelected(address);
      showToast.success('Printer Bluetooth terhubung.');
    } catch (error) {
      showToast.error(error instanceof Error ? error.message : 'Printer gagal dihubungkan.');
    } finally {
      setBusy(false);
    }
  };

  const testPrint = async () => {
    setBusy(true);
    try {
      await writeBluetooth(encodeTestTicket(paper));
      showToast.success('Uji cetak terkirim.');
    } catch (error) {
      showToast.error(error instanceof Error ? error.message : 'Uji cetak gagal.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-gray-50 p-4 lg:p-6">
      <div className="mx-auto flex w-full max-w-xl flex-col gap-4">
        <Card className="border border-gray-200 bg-white">
          <CardContent className="space-y-4 p-5">
            <div>
              <h1 className="text-xl font-bold text-gray-900">Pengaturan cetak</h1>
              <p className="mt-1 text-sm text-gray-600">
                Default mengikuti printer 58mm yang sudah dipakai Savor: huruf kecil, lebar tabel 20, dan 32 garis.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <label className="text-sm font-medium text-gray-700">
                Ukuran kertas
                <select
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  value={paper.paperWidth}
                  onChange={(event) => changeWidth(event.target.value as PaperWidth)}
                >
                  <option value="58">58 mm</option>
                  <option value="80">80 mm</option>
                </select>
              </label>
              <label className="text-sm font-medium text-gray-700">
                Ukuran huruf
                <select
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  value={paper.fontSize}
                  onChange={(event) => updatePaper({ ...paper, fontSize: event.target.value as PrintFontSize })}
                >
                  <option value="small">Kecil</option>
                  <option value="normal">Sedang</option>
                </select>
              </label>
              <label className="text-sm font-medium text-gray-700">
                Lebar tabel
                <input
                  type="number"
                  min={8}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  value={paper.tableWidth}
                  onChange={(event) => updatePaper({ ...paper, tableWidth: Number(event.target.value) })}
                />
              </label>
              <label className="text-sm font-medium text-gray-700">
                Banyak garis
                <input
                  type="number"
                  min={16}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
                  value={paper.totalLine}
                  onChange={(event) => updatePaper({ ...paper, totalLine: Number(event.target.value) })}
                />
              </label>
            </div>
          </CardContent>
        </Card>

        <Card className="border border-gray-200 bg-white">
          <CardContent className="space-y-4 p-5">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Printer Bluetooth</h2>
              <p className="mt-1 text-sm text-gray-600">
                Pasangkan printer thermal di Android, lalu pilih perangkat yang sudah terpasang.
              </p>
            </div>

            {!nativePrint && (
              <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">
                Cetak Bluetooth memakai aplikasi Android Savor. Browser biasa tetap memakai QZ, printer jaringan, atau cetak halaman.
              </p>
            )}

            <div className="flex flex-wrap gap-2">
              <Button onClick={loadDevices} disabled={!nativePrint || busy}>
                Tampilkan printer terpasang
              </Button>
              <Button variant="outline" onClick={testPrint} disabled={!nativePrint || !selected || busy}>
                Uji cetak
              </Button>
            </div>

            <div className="space-y-2">
              {devices.map((device) => (
                <button
                  key={device.address}
                  type="button"
                  onClick={() => chooseDevice(device.address)}
                  className={`w-full rounded-md border px-3 py-2 text-left text-sm ${
                    selected === device.address
                      ? 'border-primary bg-primary/10 text-primary'
                      : 'border-gray-200 bg-gray-50 text-gray-800'
                  }`}
                >
                  {device.name || 'Printer'} ({device.address})
                </button>
              ))}
            </div>

            {selected && (
              <p className="text-xs text-gray-500">Printer tersimpan: {selected}</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
