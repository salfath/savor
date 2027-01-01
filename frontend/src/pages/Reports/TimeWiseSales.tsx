import { useCallback, useEffect, useState } from 'react';
import { call, formatCurrency } from '@ury/core';
import { StatCard, DataTable, type DataTableColumn } from '@ury/ui';
import { IndianRupee, Receipt, TrendingUp, Trophy } from 'lucide-react';
import { useBranchContext } from '../../context/BranchContext';
import { BarChartCard } from '../../components/reports/charts/BarChartCard';
import { toApiDate } from '../../lib/reportDate';
import { DatePicker } from '../../components/setup/DatePicker';
import { SearchableSelect } from '../../components/common/SearchableSelect';
import { formatHourLabelId, REPORT_EMPTY_MESSAGE, REPORT_LOAD_ERROR } from './reportDisplay';

interface IntervalRow {
  interval_label: string;
  start_hour: number;
  end_hour: number;
  sales: number;
  bills: number;
  pct_of_daily_total: number;
  avg_transaction_value: number;
}

interface TimeWiseSalesData {
  branch: string | null;
  date: string;
  bucket_size_hours: number;
  intervals: IntervalRow[];
  summary: {
    total_sales: number;
    total_bills: number;
    avg_sale_per_bill: number;
    peak_interval: string | null;
    peak_interval_sales: number;
  };
}

const columns: DataTableColumn<IntervalRow>[] = [
  { key: 'interval_label', header: 'Rentang waktu', render: (r) => formatHourLabelId(r.interval_label) },
  { key: 'sales', header: 'Penjualan', render: (r) => formatCurrency(r.sales), align: 'right' },
  { key: 'bills', header: 'Tagihan', align: 'right' },
  { key: 'pct_of_daily_total', header: '% dari hari', render: (r) => `${r.pct_of_daily_total}%`, align: 'right' },
  { key: 'avg_transaction_value', header: 'Rata-rata / tagihan', render: (r) => formatCurrency(r.avg_transaction_value), align: 'right' },
];

const BUCKET_OPTIONS = [1, 2, 4];

export function TimeWiseSales() {
  const { activeBranchId } = useBranchContext();
  const [date, setDate] = useState<string>(() => toApiDate(new Date()));
  const [bucketSize, setBucketSize] = useState(2);
  const [data, setData] = useState<TimeWiseSalesData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setIsLoading(true);
    try {
      setError(null);
      const branch = activeBranchId === 'all' ? undefined : activeBranchId;
      const res = await call<{ message: TimeWiseSalesData }>('ury.ury.report_api.sales.get_time_wise_sales', {
        branch,
        date,
        bucket_size_hours: bucketSize,
      });
      setData(res.message ?? (res as unknown as TimeWiseSalesData));
    } catch (err) {
      setError(err instanceof Error ? err.message : REPORT_LOAD_ERROR);
    } finally {
      setIsLoading(false);
    }
  }, [activeBranchId, date, bucketSize]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-semibold">Penjualan per jam</h1>
          <p className="text-sm text-muted-foreground">
            Penjualan menurut jam {activeBranchId === 'all' ? '· Semua cabang' : ''}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="w-40">
            <SearchableSelect
              id="bucket-size"
              value={String(bucketSize)}
              onChange={(_, val) => setBucketSize(Number(val))}
              options={BUCKET_OPTIONS.map((b) => ({
                value: String(b),
                label: `Kelompok ${b} jam`,
              }))}
              strict
            />
          </div>
          <DatePicker
            id="timewise-sales-date"
            value={date}
            maxDate={toApiDate(new Date())}
            onChange={(_id, val) => setDate(val)}
            className="w-36"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {isLoading && !data ? (
        <div className="text-sm text-muted-foreground">Memuat...</div>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Total penjualan"
              value={formatCurrency(data.summary.total_sales)}
              icon={<IndianRupee className="w-4 h-4" />}
            />
            <StatCard label="Jumlah tagihan" value={data.summary.total_bills} icon={<Receipt className="w-4 h-4" />} />
            <StatCard
              label="Rata-rata / tagihan"
              value={formatCurrency(data.summary.avg_sale_per_bill)}
              icon={<TrendingUp className="w-4 h-4" />}
            />
            <StatCard
              label="Jam puncak"
              value={data.summary.peak_interval ? formatHourLabelId(data.summary.peak_interval) : '—'}
              delta={
                data.summary.peak_interval
                  ? { value: formatCurrency(data.summary.peak_interval_sales), direction: 'up' }
                  : undefined
              }
              icon={<Trophy className="w-4 h-4" />}
            />
          </div>

          <BarChartCard
            title="Penjualan menurut jam"
            data={data.intervals.map((row) => ({ ...row, interval_label: formatHourLabelId(row.interval_label) }))}
            xKey="interval_label"
            yKeys={['sales']}
            labels={{ sales: 'Penjualan' }}
          />

          <DataTable columns={columns} rows={data.intervals} isLoading={isLoading} emptyMessage={REPORT_EMPTY_MESSAGE} />
        </>
      ) : null}
    </div>
  );
}
