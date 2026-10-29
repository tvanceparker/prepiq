import React, { useState } from 'react';
import MenuItemModal from './MenuItemModal';
import { Button, Badge, Notice } from '../../../ui/controls';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import styles from '../../sales/Reports.module.css';
export default function MenuItemTable({
  menuItems,
  loading,
  handleUpdateMenuItem,
  handleAddMenuItem,
  showSnackbar,
}) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [pendingId, setPendingId] = useState<number | null>(null);
  const categories = Array.from(new Set(menuItems.map(item => item.category).filter(Boolean)));
  const submit = async (payload: any) => {
    if (editing) await handleUpdateMenuItem(editing.menu_item_id, payload);
    else await handleAddMenuItem(payload);
    showSnackbar(editing ? 'Menu item updated' : 'Menu item added', 'success');
    setOpen(false);
  };
  const toggle = async (item: any) => {
    setPendingId(item.menu_item_id);
    try {
      await handleUpdateMenuItem(item.menu_item_id, {
        ...item,
        is_active: !item.is_active,
      });
      showSnackbar(item.is_active ? 'Item deactivated' : 'Item reactivated', 'info');
    } catch (failure) {
      showSnackbar(failure instanceof Error ? failure.message : 'Action failed', 'error');
    } finally {
      setPendingId(null);
    }
  };
  const columns: ColumnDef<any>[] = [
    {
      accessorKey: 'name',
      header: 'Name',
    },
    {
      accessorKey: 'category',
      header: 'Category',
    },
    {
      accessorKey: 'price',
      header: 'Price',
      cell: ({ getValue }) => `$${Number(getValue()).toFixed(2)}`,
    },
    {
      accessorKey: 'is_active',
      header: 'Status',
      cell: ({ getValue }) => <Badge>{getValue() ? 'Active' : 'Inactive'}</Badge>,
    },
    {
      id: 'actions',
      header: 'Actions',
      enableSorting: false,
      enableColumnFilter: false,
      cell: ({ row }) => (
        <div className={styles.row}>
          <Button
            size="small"
            onPress={() => {
              setEditing(row.original);
              setOpen(true);
            }}
          >
            Edit
          </Button>
          <Button
            size="small"
            pending={pendingId === row.original.menu_item_id}
            onPress={() => toggle(row.original)}
          >
            {row.original.is_active ? 'Deactivate' : 'Reactivate'}
          </Button>
        </div>
      ),
    },
  ];
  return (
    <div className={styles.stack}>
      <div className={styles.row}>
        <Button
          variant="primary"
          onPress={() => {
            setEditing(null);
            setOpen(true);
          }}
        >
          Add New Item
        </Button>
      </div>
      {loading && <Notice live>Loading menu items…</Notice>}
      <DataTable
        label="Menu items"
        data={menuItems}
        columns={columns}
        getRowId={item => String(item.menu_item_id)}
      />
      <MenuItemModal
        isOpen={open}
        onClose={() => setOpen(false)}
        onSubmit={submit}
        initialData={editing}
        categories={categories}
      />
    </div>
  );
}
