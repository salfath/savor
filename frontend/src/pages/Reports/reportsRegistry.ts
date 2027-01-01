import type { LucideIcon } from 'lucide-react';
import {
  Sun,
  CalendarDays,
  Receipt,
  BarChart3,
  Clock,
  PieChart,
  Ban,
  Gauge,
  Package,
  ShoppingCart,
  Users,
  UserPlus,
  Repeat,
  UserCog,
  ClipboardList,
  Factory,
  IndianRupee,
} from 'lucide-react';

export interface ReportEntry {
  id: string;
  label: string;
  group: string;
  path: string;
  icon: LucideIcon;
}

export const reportsRegistry: ReportEntry[] = [
  { id: 'today-sales', label: 'Penjualan hari ini', group: 'Ringkasan penjualan', path: 'today-sales', icon: Sun },
  { id: 'daywise-sales', label: 'Penjualan harian', group: 'Ringkasan penjualan', path: 'daywise-sales', icon: CalendarDays },
  { id: 'daywise-invoices', label: 'Tagihan harian', group: 'Ringkasan penjualan', path: 'daywise-invoices', icon: Receipt },
  { id: 'month-wise-sales', label: 'Penjualan bulanan', group: 'Ringkasan penjualan', path: 'month-wise-sales', icon: BarChart3 },
  { id: 'time-wise-sales', label: 'Penjualan per jam', group: 'Ringkasan penjualan', path: 'time-wise-sales', icon: Clock },
  { id: 'service-wise-sales', label: 'Penjualan per jenis layanan', group: 'Ringkasan penjualan', path: 'service-wise-sales', icon: PieChart },
  { id: 'cancelled-invoices', label: 'Tagihan dibatalkan', group: 'Ringkasan penjualan', path: 'cancelled-invoices', icon: Ban },
  { id: 'average-bill-value', label: 'Rata-rata nilai tagihan', group: 'Ringkasan penjualan', path: 'average-bill-value', icon: Gauge },

  { id: 'item-wise-sales', label: 'Penjualan per menu', group: 'Pelanggan dan menu', path: 'item-wise-sales', icon: Package },
  { id: 'item-wise-purchase-history', label: 'Riwayat pembelian per bahan', group: 'Pelanggan dan menu', path: 'item-wise-purchase-history', icon: ShoppingCart },
  { id: 'customer-data', label: 'Data pelanggan', group: 'Pelanggan dan menu', path: 'customer-data', icon: Users },
  { id: 'daywise-customer-details', label: 'Detail pelanggan harian', group: 'Pelanggan dan menu', path: 'daywise-customer-details', icon: UserPlus },
  { id: 'repeated-customers', label: 'Pelanggan berulang', group: 'Pelanggan dan menu', path: 'repeated-customers', icon: Repeat },

  { id: 'employee-sales', label: 'Penjualan karyawan', group: 'Karyawan dan operasional', path: 'employee-sales', icon: UserCog },
  { id: 'employee-item-wise-sales', label: 'Penjualan menu per karyawan', group: 'Karyawan dan operasional', path: 'employee-item-wise-sales', icon: ClipboardList },
  { id: 'completed-work-orders', label: 'Pesanan produksi selesai', group: 'Karyawan dan operasional', path: 'completed-work-orders', icon: Factory },

  { id: 'daily-pnl', label: 'Laba rugi harian', group: 'Keuangan', path: 'daily-pnl', icon: IndianRupee },
];

export function groupReports(reports: ReportEntry[]): Record<string, ReportEntry[]> {
  return reports.reduce<Record<string, ReportEntry[]>>((acc, report) => {
    if (!acc[report.group]) {
      acc[report.group] = [];
    }
    acc[report.group].push(report);
    return acc;
  }, {});
}
