import React from 'react';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import styles from '../Reports.module.css';
export function ChartValues({ label, data }: { label: string; data: any[] }) {
  const keys = Array.from(new Set(data.flatMap(row => Object.keys(row || {}))));
  const columns: ColumnDef<any>[] = keys.map(key => ({
    accessorKey: key,
    header: key.replace(/_/g, ' ').replace(/^./, value => value.toUpperCase()),
    cell: ({ getValue }) => {
      const value = getValue();
      return value == null
        ? '—'
        : typeof value === 'object'
          ? JSON.stringify(value)
          : String(value);
    },
  }));
  return (
    <details className={styles.chartSummary}>
      <summary>
        View {label.toLowerCase()} values ({data.length} records)
      </summary>
      <DataTable label={`${label} values`} data={data} columns={columns} />
    </details>
  );
}
export default function ReportChart({
  label,
  data,
  children,
}: {
  label: string;
  data: any[];
  children: React.ReactNode;
}) {
  return (
    <figure className={styles.figure}>
      <div className={styles.chart} role="img" aria-label={label}>
        {children}
      </div>
      <ChartValues label={label} data={data} />
    </figure>
  );
}
