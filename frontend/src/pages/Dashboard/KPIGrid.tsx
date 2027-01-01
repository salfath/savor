import React from 'react';
import { formatCurrency } from '@ury/core';
import { Card, Spinner } from '@ury/ui';
import { DashboardSummary } from '../../services/dashboard';
const uryPosLogo = '/assets/ury/savor/logo.svg';
const uryMosaicLogo = '/assets/ury/savor/logo.svg';

interface LinkCardProps {
  logoSrc: string;
  label: string;
  href: string;
}

const LinkCard: React.FC<LinkCardProps> = ({ logoSrc, label, href }) => {
  return (
    <a href={href} className="block outline-none h-full">
      <Card className="h-full rounded-lg border border-gray-200 bg-white p-5 shadow-xs transition-all duration-200 hover:shadow-md hover:border-primary/20">
        <div className="flex h-8 items-center mb-2">
          <img src={logoSrc} alt="Savor" className="h-full w-auto object-contain" />
        </div>
        <h3 className="mt-2 text-2xl font-bold text-gray-900 tracking-tight">{label}</h3>
      </Card>
    </a>
  );
};

interface KPIGridProps {
  summary: DashboardSummary | null;
  loading: boolean;
}

interface KPICardProps {
  title: string;
  value: string;
  loading?: boolean;
}

const KPICard: React.FC<KPICardProps> = ({ title, value, loading }) => {
  return (
    <Card className="rounded-lg border border-gray-200 bg-white p-5 shadow-xs transition-all duration-200 hover:shadow-md hover:border-primary/20">
      <p className="text-xs font-semibold uppercase tracking-wider text-gray-500">{title}</p>
      {loading ? (
        <div className="mt-2 flex items-center space-x-2">
          <Spinner className="w-4 h-4 text-primary" hideMessage />
          <span className="text-sm text-gray-400">Memuat...</span>
        </div>
      ) : (
        <h3 className="mt-2 text-2xl font-bold text-gray-900 tracking-tight">{value}</h3>
      )}
    </Card>
  );
};

export const KPIGrid: React.FC<KPIGridProps> = ({ summary, loading }) => {
  const todaySales = summary?.today_sales ?? 0;
  const ordersToday = summary?.today_orders ?? 0;
  const occupiedTables = summary?.occupied_tables ?? 0;
  const totalTables = summary?.total_tables ?? 0;
  const aov = summary?.avg_order_value ?? 0;
  const pendingOrders = summary?.pending_kitchen_orders ?? 0;

  const occupancyRate = totalTables > 0 ? Math.round((occupiedTables / totalTables) * 100) : 0;

  return (
    <section className="w-full">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <LinkCard
          logoSrc={uryPosLogo}
          label="Kasir"
          href="/pos"
        />

        <LinkCard
          logoSrc={uryMosaicLogo}
          label="Dapur"
          href="/mosaic"
        />

        <KPICard
          title="Penjualan hari ini"
          value={formatCurrency(todaySales)}
          loading={loading}
        />

        <KPICard
          title="Pesanan hari ini"
          value={ordersToday.toString()}
          loading={loading}
        />

        <KPICard
          title="Okupansi meja"
          value={`${occupancyRate}%`}
          loading={loading}
        />

        <KPICard
          title="Meja terisi"
          value={`${occupiedTables} / ${totalTables}`}
          loading={loading}
        />

        <KPICard
          title="Rata-rata nilai pesanan"
          value={formatCurrency(aov)}
          loading={loading}
        />

        <KPICard
          title="Pesanan dapur tertunda"
          value={`${pendingOrders} pesanan dapur`}
          loading={loading}
        />
      </div>
    </section>
  );
};

export default KPIGrid;
