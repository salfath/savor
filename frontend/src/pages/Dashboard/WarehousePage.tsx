import React, { useEffect, useMemo, useState } from 'react';
import { Package, Plus } from 'lucide-react';
import { Badge, Button, Card, Input, Spinner, showToast } from '@ury/ui';
import { call } from '@ury/core';
import { useBranchContext } from '../../context/BranchContext';
import { SearchableSelect } from '../../components/common/SearchableSelect';

type StockFilter = 'all' | 'habis' | 'sedikit' | 'cukup';

interface StockRow {
  item_code: string;
  item_name: string;
  stock_uom: string;
  qty: number;
  status: 'habis' | 'sedikit' | 'cukup';
}

interface PurchaseItemOption {
  name: string;
  item_name: string;
  stock_uom: string;
}

interface SupplierOption {
  name: string;
  supplier_name: string;
}

interface PurchaseLine {
  item_code: string;
  qty: string;
  rate: string;
}

const FILTERS: { id: StockFilter; label: string }[] = [
  { id: 'all', label: 'Semua' },
  { id: 'habis', label: 'Habis' },
  { id: 'sedikit', label: 'Sedikit' },
  { id: 'cukup', label: 'Cukup' },
];

const STATUS_LABEL: Record<StockRow['status'], string> = {
  habis: 'Habis',
  sedikit: 'Sedikit',
  cukup: 'Cukup',
};

export const WarehousePage: React.FC = () => {
  const { activeBranchId } = useBranchContext();
  const [filter, setFilter] = useState<StockFilter>('all');
  const [loading, setLoading] = useState(true);
  const [warehouse, setWarehouse] = useState('');
  const [rows, setRows] = useState<StockRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [suppliers, setSuppliers] = useState<SupplierOption[]>([]);
  const [items, setItems] = useState<PurchaseItemOption[]>([]);
  const [supplier, setSupplier] = useState('');
  const [newSupplier, setNewSupplier] = useState('');
  const [newItem, setNewItem] = useState('');
  const [lines, setLines] = useState<PurchaseLine[]>([{ item_code: '', qty: '1', rate: '0' }]);
  const [saving, setSaving] = useState(false);

  const branchReady = Boolean(activeBranchId && activeBranchId !== 'all');

  const loadStock = async () => {
    if (!branchReady) {
      setLoading(false);
      setRows([]);
      setError('Pilih cabang di kepala halaman untuk melihat stok bahan.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [stockRes, optionRes] = await Promise.all([
        call<any>('ury.ury.api.warehouse.get_warehouse_stock', {
          branch: activeBranchId,
          stock_filter: filter,
        }),
        call<any>('ury.ury.api.warehouse.get_purchase_options', { branch: activeBranchId }),
      ]);
      const stock = stockRes.message || stockRes;
      const options = optionRes.message || optionRes;
      setWarehouse(stock.warehouse || options.warehouse || '');
      setRows(stock.items || []);
      setSuppliers(options.suppliers || []);
      setItems(options.items || []);
    } catch (err: any) {
      setRows([]);
      setError(err?.message || 'Stok bahan gagal dimuat.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadStock();
  }, [activeBranchId, filter]);

  const itemOptions = useMemo(
    () => items.map((item) => ({ value: item.name, label: item.item_name })),
    [items],
  );
  const supplierOptions = useMemo(
    () => suppliers.map((row) => ({ value: row.name, label: row.supplier_name || row.name })),
    [suppliers],
  );

  const addSupplier = async () => {
    if (!newSupplier.trim()) return;
    try {
      const res = await call<any>('ury.ury.api.warehouse.create_supplier', {
        supplier_name: newSupplier.trim(),
      });
      const created = res.message || res;
      setNewSupplier('');
      setSupplier(created.name);
      showToast.success('Pemasok ditambahkan');
      await loadStock();
    } catch (err: any) {
      showToast.error(err?.message || 'Pemasok gagal ditambahkan');
    }
  };

  const addItem = async () => {
    if (!newItem.trim()) return;
    try {
      await call('ury.ury.api.warehouse.create_stock_item', { item_name: newItem.trim() });
      setNewItem('');
      showToast.success('Bahan stok ditambahkan');
      await loadStock();
    } catch (err: any) {
      showToast.error(err?.message || 'Bahan gagal ditambahkan');
    }
  };

  const submitPurchase = async () => {
    const payload = lines
      .filter((line) => line.item_code)
      .map((line) => ({
        item_code: line.item_code,
        qty: Number(line.qty),
        rate: Number(line.rate),
      }));
    if (!supplier || payload.length === 0) {
      showToast.error('Pilih pemasok dan minimal satu bahan');
      return;
    }
    setSaving(true);
    try {
      const res = await call<any>('ury.ury.api.warehouse.create_direct_purchase', {
        branch: activeBranchId,
        supplier,
        items: payload,
      });
      const result = res.message || res;
      showToast.success(`Stok masuk lewat ${result.purchase_receipt}`);
      setLines([{ item_code: '', qty: '1', rate: '0' }]);
      await loadStock();
    } catch (err: any) {
      showToast.error(err?.message || 'Pembelian langsung gagal');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-gray-900">Stok bahan</h1>
        <p className="text-sm text-gray-500 mt-1">
          Stok bahan mengikuti lokasi stok pada pengaturan kasir cabang. Habis berarti jumlah nol atau kurang, sedikit 1 sampai 10.
        </p>
        {warehouse && <p className="text-xs text-gray-400 mt-1">Lokasi stok: {warehouse}</p>}
      </div>

      <div className="flex flex-wrap gap-2">
        {FILTERS.map((entry) => (
          <Button
            key={entry.id}
            variant={filter === entry.id ? 'default' : 'outline'}
            onClick={() => setFilter(entry.id)}
          >
            {entry.label}
          </Button>
        ))}
      </div>

      {loading ? (
        <div className="py-16 flex items-center justify-center bg-white rounded-lg border border-gray-200">
          <Spinner className="w-8 h-8 text-primary" message="Memuat stok..." />
        </div>
      ) : error ? (
        <Card className="p-8 text-center text-gray-700">{error}</Card>
      ) : rows.length === 0 ? (
        <Card className="p-8 text-center">
          <Package className="w-8 h-8 mx-auto text-primary mb-3" />
          <p className="text-gray-700">Belum ada bahan stok pada saringan ini.</p>
        </Card>
      ) : (
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
          <table className="w-full text-left text-sm text-gray-600">
            <thead className="bg-gray-50 border-b border-gray-100 text-xs uppercase text-gray-500 font-semibold">
              <tr>
                <th className="px-6 py-4">Bahan</th>
                <th className="px-6 py-4">Jumlah</th>
                <th className="px-6 py-4">Satuan</th>
                <th className="px-6 py-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {rows.map((row) => (
                <tr key={row.item_code}>
                  <td className="px-6 py-4 font-semibold text-gray-900">{row.item_name}</td>
                  <td className="px-6 py-4 font-mono">{row.qty}</td>
                  <td className="px-6 py-4">{row.stock_uom}</td>
                  <td className="px-6 py-4">
                    <Badge variant={row.status === 'habis' ? 'warning' : row.status === 'sedikit' ? 'outline' : 'success'} size="sm">
                      {STATUS_LABEL[row.status]}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {branchReady && (
        <Card className="p-6 space-y-4">
          <h2 className="text-lg font-semibold text-gray-900">Pembelian langsung</h2>
          <p className="text-sm text-gray-500">
            Barang diterima ke lokasi stok cabang melalui pesanan beli dan barang diterima. Pembayaran kas tidak dicatat di sini.
          </p>

          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">Pemasok</label>
              <SearchableSelect
                id="warehouse-supplier"
                options={supplierOptions}
                value={supplier}
                onChange={(_, value) => setSupplier(value)}
                placeholder="Pilih pemasok"
              />
            </div>
            <div className="flex items-end gap-2">
              <div className="flex-1">
                <label className="block text-sm font-medium text-gray-700 mb-1.5">Pemasok baru</label>
                <Input value={newSupplier} onChange={(event) => setNewSupplier(event.target.value)} placeholder="Nama pemasok" />
              </div>
              <Button variant="outline" onClick={addSupplier}>Tambah</Button>
            </div>
          </div>

          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label className="block text-sm font-medium text-gray-700 mb-1.5">Bahan stok baru</label>
              <Input value={newItem} onChange={(event) => setNewItem(event.target.value)} placeholder="Contoh: Beras" />
            </div>
            <Button variant="outline" onClick={addItem}>
              <Plus className="w-4 h-4 mr-1.5" />
              Tambah bahan
            </Button>
          </div>

          <div className="space-y-3">
            {lines.map((line, index) => (
              <div key={index} className="grid gap-2 md:grid-cols-4">
                <SearchableSelect
                  id={`warehouse-item-${index}`}
                  options={itemOptions}
                  value={line.item_code}
                  onChange={(_, value) =>
                    setLines((current) => current.map((row, rowIndex) => (rowIndex === index ? { ...row, item_code: value } : row)))
                  }
                  placeholder="Pilih bahan"
                />
                <Input
                  type="number"
                  min="0"
                  value={line.qty}
                  onChange={(event) =>
                    setLines((current) => current.map((row, rowIndex) => (rowIndex === index ? { ...row, qty: event.target.value } : row)))
                  }
                  placeholder="Jumlah"
                />
                <Input
                  type="number"
                  min="0"
                  value={line.rate}
                  onChange={(event) =>
                    setLines((current) => current.map((row, rowIndex) => (rowIndex === index ? { ...row, rate: event.target.value } : row)))
                  }
                  placeholder="Harga"
                />
                <Button
                  variant="outline"
                  onClick={() => setLines((current) => current.filter((_, rowIndex) => rowIndex !== index))}
                  disabled={lines.length === 1}
                >
                  Hapus
                </Button>
              </div>
            ))}
          </div>

          <div className="flex gap-2">
            <Button variant="outline" onClick={() => setLines((current) => [...current, { item_code: '', qty: '1', rate: '0' }])}>
              Tambah baris
            </Button>
            <Button onClick={submitPurchase} disabled={saving}>
              {saving ? 'Menyimpan...' : 'Terima pembelian'}
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
};
