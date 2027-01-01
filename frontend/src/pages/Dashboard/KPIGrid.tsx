import React from 'react';
import { formatCurrency } from '@ury/core';
import { Card, Spinner } from '@ury/ui';
import { ChefHat, Wallet } from 'lucide-react';
import { DashboardSummary } from '../../services/dashboard';

interface LinkCardProps {
  icon: React.ElementType;
  label: string;
  hint: string;
  href: string;
}

const LinkCard: React.FC<LinkCardProps> = ({ icon: Icon, label, hint, href }) => {
  return (
    <a href={href} className="block outline-none h-full">
      <Card className="h-full rounded-xl border border-border bg-card p-5 shadow-xs transition-all duration-200 hover:shadow-md hover:border-primary/30">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <Icon className="h-5 w-5" />
        </div>
        <h3 className="mt-4 text-2xl font-semibold text-foreground tracking-tight">{label}</h3>
        <p className="mt-1 text-sm text-muted-foreground">{hint}</p>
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
    <Card className="rounded-xl border border-border bg-card p-5 shadow-xs transition-all duration-200 hover:shadow-md hover:border-primary/30">
      <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">{title}</p>
      {loading ? (
        <div className="mt-2 flex items-center space-x-2">
          <Spinner className="w-4 h-4 text-primary" hideMessage />
          <span className="text-sm text-muted-foreground">Memuat...</span>
        </div>
      ) : (
        <h3 className="mt-2 text-2xl font-semibold text-foreground tracking-tight">{value}</h3>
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
          icon={Wallet}
          label="Kasir"
          hint="Buka sesi dan tutup tagihan"
          href="/pos"
        />

        <LinkCard
          icon={ChefHat}
          label="Dapur"
          hint="Lihat tiket dan tandai siap"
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
          title="Keterisian meja"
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
