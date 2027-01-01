import React, { useEffect, useState } from 'react';
import { QrCode, Copy, Printer } from 'lucide-react';
import { Button, Card, Spinner, showToast } from '@ury/ui';
import { call } from '@ury/core';
import { useBranchContext } from '../../context/BranchContext';

interface QrLink {
  table?: string;
  path: string;
  url: string;
  svg: string;
}

interface QrResponse {
  profile: string;
  tables: QrLink[];
  pickup: QrLink | null;
}

export const QrPage: React.FC = () => {
  const { activeBranchId } = useBranchContext();
  const [loading, setLoading] = useState(true);
  const [activating, setActivating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [data, setData] = useState<QrResponse | null>(null);

  const loadLinks = async () => {
    if (!activeBranchId || activeBranchId === 'all') {
      setLoading(false);
      setData(null);
      setError('Pilih cabang di kepala halaman untuk melihat QR meja.');
      setNeedsSetup(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const res = await call<any>('ury.ury.api.table_qr.list_table_qr_links', {
        branch: activeBranchId,
      });
      setData(res.message || res);
      setNeedsSetup(false);
    } catch (err: any) {
      const message = err?.message || 'QR meja gagal dimuat.';
      setData(null);
      setError(message);
      setNeedsSetup(String(message).includes('belum aktif'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLinks();
  }, [activeBranchId]);

  const activateQr = async () => {
    setActivating(true);
    try {
      await call('ury.ury.api.table_qr.ensure_qr_ordering', { branch: activeBranchId });
      showToast.success('Pesan dari meja sudah aktif');
      await loadLinks();
    } catch (err: any) {
      showToast.error(err?.message || 'Pesan dari meja gagal diaktifkan');
    } finally {
      setActivating(false);
    }
  };

  const copyLink = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      showToast.success('Tautan QR disalin');
    } catch {
      showToast.error('Tautan gagal disalin');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-gray-900">QR meja</h1>
          <p className="text-sm text-gray-500 mt-1">
            Cetak kode bertanda tangan untuk pesan dari meja. Tamu memindai kode ini, bukan kata sandi tetap.
          </p>
        </div>
        <Button variant="outline" onClick={() => window.print()} className="print:hidden">
          <Printer className="w-4 h-4 mr-1.5" />
          Cetak
        </Button>
      </div>

      {loading ? (
        <div className="py-16 flex items-center justify-center bg-white rounded-lg border border-gray-200">
          <Spinner className="w-8 h-8 text-primary" message="Memuat QR..." />
        </div>
      ) : error ? (
        <Card className="p-8 text-center">
          <QrCode className="w-8 h-8 mx-auto text-primary mb-3" />
          <p className="text-gray-700 mb-4">{error}</p>
          {needsSetup && (
            <Button onClick={activateQr} disabled={activating}>
              {activating ? 'Mengaktifkan...' : 'Aktifkan pesan dari meja'}
            </Button>
          )}
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data?.pickup && (
            <Card className="rounded-2xl border border-border bg-card p-5 shadow-sm">
              <h2 className="font-semibold text-gray-900 mb-3">Ambil sendiri</h2>
              <div
                className="mx-auto w-40 h-40 [&>svg]:w-full [&>svg]:h-full"
                dangerouslySetInnerHTML={{ __html: data.pickup.svg }}
              />
              <p className="mt-3 break-all text-xs text-gray-500">{data.pickup.url}</p>
              <Button variant="outline" className="mt-3 w-full print:hidden" onClick={() => copyLink(data.pickup!.url)}>
                <Copy className="w-4 h-4 mr-1.5" />
                Salin tautan
              </Button>
            </Card>
          )}
          {(data?.tables || []).map((row) => (
            <Card key={row.table} className="rounded-2xl border border-border bg-card p-5 shadow-sm">
              <h2 className="font-semibold text-gray-900 mb-3">Meja {row.table}</h2>
              <div
                className="mx-auto w-40 h-40 [&>svg]:w-full [&>svg]:h-full"
                dangerouslySetInnerHTML={{ __html: row.svg }}
              />
              <p className="mt-3 break-all text-xs text-gray-500">{row.url}</p>
              <Button variant="outline" className="mt-3 w-full print:hidden" onClick={() => copyLink(row.url)}>
                <Copy className="w-4 h-4 mr-1.5" />
                Salin tautan
              </Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
