import React, { useState } from 'react';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import { Button, Field, ComboBoxField, ModalDialog, Notice, Toast } from '../../../ui/controls';
import styles from '../Reports.module.css';
export default function SalesExplorerTable({
  data = [],
  loading,
  updateSaleRecord,
  salesChannels = [],
}) {
  const [editing, setEditing] = useState<any>(null);
  const [quantity, setQuantity] = useState('');
  const [channel, setChannel] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const open = (sale: any) => {
    setEditing(sale);
    setQuantity(String(sale.quantity_sold));
    setChannel(sale.sales_channel || '');
    setError('');
  };
  const save = async () => {
    const parsed = Number(quantity);
    if (!quantity.trim() || !Number.isFinite(parsed) || !Number.isInteger(parsed) || parsed < 0) {
      setError('Quantity must be a non-negative whole number.');
      return;
    }
    setPending(true);
    setError('');
    try {
      await updateSaleRecord(editing.sale_id, {
        sale_timestamp: editing.sale_timestamp,
        menu_item_id: editing.menu_item_id,
        quantity_sold: parsed,
        sales_channel: channel,
      });
      setEditing(null);
      setSaved(true);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Failed to update sale.');
    } finally {
      setPending(false);
    }
  };
  const columns: ColumnDef<any>[] = [
    {
      accessorKey: 'sale_timestamp',
      header: 'Date',
      cell: ({ getValue }) => new Date(String(getValue())).toLocaleString(),
    },
    {
      accessorKey: 'menu_item_name',
      header: 'Menu Item',
    },
    {
      accessorKey: 'quantity_sold',
      header: 'Quantity',
    },
    {
      accessorKey: 'sales_channel',
      header: 'Channel',
    },
    {
      accessorKey: 'revenue',
      header: 'Revenue',
      cell: ({ getValue }) => `$${Number(getValue() || 0).toFixed(2)}`,
    },
    {
      id: 'actions',
      header: 'Actions',
      enableSorting: false,
      enableColumnFilter: false,
      cell: ({ row }) => (
        <Button
          size="small"
          onPress={() => open(row.original)}
          aria-label={`Edit sale ${row.original.sale_id}`}
        >
          Edit
        </Button>
      ),
    },
  ];
  return (
    <>
      {loading && <Notice live>Loading sales records…</Notice>}
      <DataTable
        label="Sales records"
        data={data}
        columns={columns}
        getRowId={sale => String(sale.sale_id)}
        emptyMessage="No sales data available."
      />
      <ModalDialog
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title="Edit Sale"
        pending={pending}
        actions={
          <>
            <Button onPress={() => setEditing(null)} isDisabled={pending}>
              Cancel
            </Button>
            <Button variant="primary" onPress={save} pending={pending}>
              Save
            </Button>
          </>
        }
      >
        <div className={styles.form}>
          {error && <Notice tone="error">{error}</Notice>}
          <Field
            label="Quantity"
            type="number"
            min={0}
            step={1}
            value={quantity}
            onChange={event => setQuantity(event.target.value)}
          />
          <ComboBoxField
            label="Sales Channel"
            value={channel || null}
            options={salesChannels.map(value => ({
              id: value,
              label: value,
            }))}
            onChange={value => setChannel(value || '')}
          />
        </div>
      </ModalDialog>
      {saved && (
        <Toast
          message="Sale updated successfully!"
          tone="success"
          onClose={() => setSaved(false)}
        />
      )}
    </>
  );
}
