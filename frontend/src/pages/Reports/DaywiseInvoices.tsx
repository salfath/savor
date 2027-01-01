import { useCallback, useEffect, useState } from 'react';
import { call, formatCurrency } from '@ury/core';
import { DataTable, type DataTableColumn, Button } from '@ury/ui';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useBranchContext } from '../../context/BranchContext';
import { DateRangeFilter, type DateRangeValue } from '../../components/reports/DateRangeFilter';
import { startOfMonth, endOfDay } from 'date-fns';
import { toApiDate } from '../../lib/reportDate';
import { formatPaymentModeId, REPORT_EMPTY_MESSAGE, REPORT_LOAD_ERROR } from './reportDisplay';

interface InvoiceRow {
  date: string;
  time: string;
  invoice: string;
  item_total: number;
  total_taxes: number;
  grand_total: number;
  round_off: number;
  rounded_total: number;
  received_amount: number;
  change_amount: number;
  cash_discounts: number;
  payment_mode: string | null;
}

interface DaywiseInvoicesData {
  invoices: InvoiceRow[];
  pagination: { page: number; page_size: number; total: number; total_pages: number };
}

const columns: DataTableColumn<InvoiceRow>[] = [
  { key: 'date', header: 'Tanggal' },
  { key: 'time', header: 'Waktu' },
  { key: 'invoice', header: 'Tagihan' },
  { key: 'item_total', header: 'Total menu', render: (r) => formatCurrency(r.item_total), align: 'right' },
  { key: 'total_taxes', header: 'Pajak', render: (r) => formatCurrency(r.total_taxes), align: 'right' },
  { key: 'grand_total', header: 'Total akhir', render: (r) => formatCurrency(r.grand_total), align: 'right' },
  { key: 'received_amount', header: 'Diterima', render: (r) => formatCurrency(r.received_amount), align: 'right' },
  { key: 'cash_discounts', header: 'Diskon tunai', render: (r) => formatCurrency(r.cash_discounts), align: 'right' },
  { key: 'payment_mode', header: 'Metode bayar', render: (r) => formatPaymentModeId(r.payment_mode) },
];

const PAGE_SIZE = 50;

export function DaywiseInvoices() {
  const { activeBranchId } = useBranchContext();
  const [range, setRange] = useState<DateRangeValue>(() => ({
    from: startOfMonth(new Date()),
    to: endOfDay(new Date()),
  }));
  const [page, setPage] = useState(1);
  const [data, setData] = useState<DaywiseInvoicesData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    try {
      setError(null);
      const branch = activeBranchId === 'all' ? undefined : activeBranchId;
      const res = await call<{ message: DaywiseInvoicesData }>('ury.ury.report_api.sales.get_daywise_invoices', {
        branch,
        start_date: toApiDate(range.from),
        end_date: toApiDate(range.to),
        page,
        page_size: PAGE_SIZE,
      });
      setData(res.message ?? (res as unknown as DaywiseInvoicesData));
    } catch (err) {
      setError(err instanceof Error ? err.message : REPORT_LOAD_ERROR);
    } finally {
      setIsLoading(false);
    }
  }, [activeBranchId, range, page]);

  useEffect(() => {
    setPage(1);
  }, [activeBranchId, range]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const pagination = data?.pagination;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold">Tagihan harian</h1>
          <p className="text-sm text-muted-foreground">
            Rincian per tagihan {activeBranchId === 'all' ? '· Semua cabang' : ''}
            {pagination ? ` · ${pagination.total} tagihan` : ''}
          </p>
        </div>
        <DateRangeFilter value={range} onChange={setRange} />
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <DataTable columns={columns} rows={data?.invoices ?? []} isLoading={isLoading} emptyMessage={REPORT_EMPTY_MESSAGE} />

      {pagination && pagination.total_pages > 1 && (
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            Halaman {pagination.page} dari {pagination.total_pages}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft className="w-4 h-4" /> Sebelumnya
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= pagination.total_pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Berikutnya <ChevronRight className="w-4 h-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
