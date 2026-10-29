import React from 'react';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
export default function AccuracyTable({ data }) {
  const columns: ColumnDef<any>[] = [
    ...(data.some(row => row.source === 'daily') ? [{ accessorKey: 'date', header: 'Date' }] : []),
    { accessorKey: 'menu_item_name', header: 'Menu Item' },
    { accessorKey: 'forecasted', header: 'Forecasted Total' },
    { accessorKey: 'actual', header: 'Actual Total' },
    { accessorKey: 'forecast_error', header: 'Total Error' },
    {
      accessorKey: 'error_percentage',
      header: 'Error %',
      cell: ({ getValue }) => (getValue() == null ? '—' : `${Number(getValue()).toFixed(2)}%`),
    },
    { accessorKey: 'source', header: 'Source' },
  ];
  return (
    <>
      <h2>Forecast Accuracy Summary (Overall Forecast Period)</h2>
      <DataTable
        label="Forecast accuracy summary"
        data={data}
        columns={columns}
        emptyMessage="No forecast accuracy summary data available."
      />
    </>
  );
}
