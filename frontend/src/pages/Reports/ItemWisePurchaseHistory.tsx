import { useCallback, useEffect, useState } from 'react';
import { call, formatCurrency } from '@ury/core';
import { StatCard, DataTable, type DataTableColumn } from '@ury/ui';
import { Package, IndianRupee } from 'lucide-react';
import { useBranchContext } from '../../context/BranchContext';
import { DateRangeFilter, type DateRangeValue } from '../../components/reports/DateRangeFilter';
import { toApiDate } from '../../lib/reportDate';
import { startOfMonth, endOfDay } from 'date-fns';
import { REPORT_LOAD_ERROR } from './reportDisplay';

interface PurchaseItemRow {
  item_code: string;
  item_name: string;
  qty: number;
  avg_rate: number;
  amount: number;
  purchase_count: number;
  supplier_count: number;
}

interface ItemWisePurchaseHistoryData {
  items: PurchaseItemRow[];
  summary: { total_qty: number; total_amount: number };
}

const columns: DataTableColumn<PurchaseItemRow>[] = [
  { key: 'item_name', header: 'Bahan' },
  { key: 'qty', header: 'Jumlah dibeli', align: 'right' },
  { key: 'avg_rate', header: 'Harga rata-rata', render: (r) => formatCurrency(r.avg_rate), align: 'right' },
  { key: 'amount', header: 'Total belanja', render: (r) => formatCurrency(r.amount), align: 'right' },
  { key: 'purchase_count', header: 'Jumlah pembelian', align: 'right' },
  { key: 'supplier_count', header: 'Jumlah pemasok', align: 'right' },
];

export function ItemWisePurchaseHistory() {
  const { activeBranchId } = useBranchContext();
  const [range, setRange] = useState<DateRangeValue>(() => ({
    from: startOfMonth(new Date()),
    to: endOfDay(new Date()),
  }));
  const [data, setData] = useState<ItemWisePurchaseHistoryData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    try {
      setError(null);
      const branch = activeBranchId === 'all' ? undefined : activeBranchId;
      const res = await call<{ message: ItemWisePurchaseHistoryData }>(
        'ury.ury.report_api.items.get_item_wise_purchase_history',
        { branch, start_date: toApiDate(range.from), end_date: toApiDate(range.to) },
      );
      setData(res.message ?? (res as unknown as ItemWisePurchaseHistoryData));
    } catch (err) {
      setError(err instanceof Error ? err.message : REPORT_LOAD_ERROR);
    } finally {
      setIsLoading(false);
    }
  }, [activeBranchId, range]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold">Riwayat pembelian per bahan</h1>
          <p className="text-sm text-muted-foreground">
            Pengadaan per bahan {activeBranchId === 'all' ? '· Semua cabang' : ''}
          </p>
        </div>
        <DateRangeFilter value={range} onChange={setRange} />
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {data && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <StatCard label="Jumlah dibeli" value={data.summary.total_qty} icon={<Package className="w-4 h-4" />} />
          <StatCard
            label="Total belanja"
            value={formatCurrency(data.summary.total_amount)}
            icon={<IndianRupee className="w-4 h-4" />}
          />
        </div>
      )}

      <DataTable
        columns={columns}
        rows={data?.items ?? []}
        isLoading={isLoading}
        emptyMessage="Belum ada catatan pembelian pada rentang ini."
      />
    </div>
  );
}
