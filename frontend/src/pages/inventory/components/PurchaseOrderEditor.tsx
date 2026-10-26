import { useState } from 'react';
import { Minus, Plus, Trash2, X } from 'lucide-react';
import { Button, Field, ModalDialog, ComboBoxField, Badge, Notice } from '../../../ui/controls';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import { Panel, workspaceStyles as s } from '../../../ui/workspace';
import type {
  PurchaseOrder,
  PurchaseOrderItem,
  IngredientName,
} from '../../../interfaces/inventory';
import type { PurchaseOrdersActions } from '../hooks/usePurchaseOrders';
import {
  getOrderSourceLabel,
  getSupplierLabel,
  formatOrderDateLabel,
  getExplanationEmptyState,
} from './purchaseOrderPresentation';
import ReorderExplanation from './ReorderExplanation';

interface PurchaseOrderEditorProps {
  order: PurchaseOrder;
  ingredientNames: IngredientName[];
  actions: Pick<
    PurchaseOrdersActions,
    | 'addItemMut'
    | 'updateItemMut'
    | 'removeItemMut'
    | 'deleteOrderMut'
    | 'deleteError'
    | 'updateStatusMut'
    | 'showToast'
  >;
  onClose: () => void;
  onReceive: (order: PurchaseOrder) => void;
}

/** Stable component identity keeps line forms intact when queries or notifications update. */
export default function PurchaseOrderEditor({
  order,
  ingredientNames,
  actions,
  onClose,
  onReceive,
}: PurchaseOrderEditorProps) {
  const { addItemMut, updateItemMut, removeItemMut, deleteOrderMut, updateStatusMut, showToast } =
    actions;
  const [confirmDeleteDraft, setConfirmDeleteDraft] = useState(false);
  const [selIngredient, setSelIngredient] = useState<IngredientName | null>(null);
  const [qty, setQty] = useState('');
  const [unit, setUnit] = useState('unit');
  const [price, setPrice] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editQty, setEditQty] = useState('');

  const addItem = () => {
    if (
      !selIngredient ||
      !Number.isFinite(Number(qty)) ||
      Number(qty) <= 0 ||
      !price.trim() ||
      !Number.isFinite(Number(price)) ||
      Number(price) < 0 ||
      !unit.trim()
    ) {
      showToast('Fill ingredient, quantity and price.', 'warning');
      return;
    }
    addItemMut.mutate(
      {
        order_id: order.order_id,
        item: {
          ingredient_id: selIngredient.ingredient_id,
          quantity_ordered: Number(qty),
          unit: unit.trim(),
          unit_price: Number(price),
        },
      },
      {
        onSuccess: () => {
          setSelIngredient(null);
          setQty('');
          setPrice('');
        },
      }
    );
  };

  const beginEdit = (item: PurchaseOrderItem) => {
    if (order.status !== 'cart') return;
    setEditingId(item.order_item_id);
    setEditQty(item.quantity_ordered.toString());
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditQty('');
  };

  const saveEdit = () => {
    if (editingId === null) return;
    const qtyVal = Number(editQty);
    if (!Number.isFinite(qtyVal) || qtyVal <= 0) {
      showToast('Enter a valid quantity.', 'warning');
      return;
    }
    updateItemMut.mutate(
      {
        order_id: order.order_id,
        order_item_id: editingId,
        updates: {
          quantity_ordered: qtyVal,
        },
      },
      {
        onSuccess: () => {
          cancelEdit();
        },
      }
    );
  };

  const total = order.items.reduce((sum, item) => sum + (Number(item.total_item_price) || 0), 0);
  const draft = order.status === 'cart';
  const busy =
    addItemMut.isPending ||
    updateItemMut.isPending ||
    removeItemMut.isPending ||
    deleteOrderMut.isPending ||
    updateStatusMut.isPending;
  const nudge = (item: PurchaseOrderItem, delta: number) =>
    updateItemMut.mutate({
      order_id: order.order_id,
      order_item_id: item.order_item_id,
      updates: { quantity_ordered: Math.max(1, item.quantity_ordered + delta) },
    });
  const columns: ColumnDef<PurchaseOrderItem>[] = [
    { accessorKey: 'ingredient_name', header: 'Ingredient', size: 200 },
    {
      accessorKey: 'quantity_ordered',
      header: 'Ordered',
      size: 280,
      cell: ({ row }) =>
        editingId === row.original.order_item_id ? (
          <div className={s.stack}>
            <Field
              label={`Quantity for ${row.original.ingredient_name}`}
              value={editQty}
              inputMode="decimal"
              onChange={event => setEditQty(event.target.value)}
              disabled={busy}
            />
            <div className={s.actions}>
              <Button size="small" onPress={saveEdit} pending={updateItemMut.isPending}>
                Save quantity
              </Button>
              <Button size="small" onPress={cancelEdit}>
                Cancel edit
              </Button>
            </div>
          </div>
        ) : (
          <div className={s.actions}>
            {draft && (
              <Button
                size="small"
                aria-label={`Decrease ${row.original.ingredient_name}`}
                onPress={() => nudge(row.original, -1)}
                isDisabled={busy}
              >
                <Minus aria-hidden="true" />
              </Button>
            )}
            <span>
              {row.original.quantity_ordered} {row.original.unit}
            </span>
            {draft && (
              <>
                <Button
                  size="small"
                  aria-label={`Increase ${row.original.ingredient_name}`}
                  onPress={() => nudge(row.original, 1)}
                  isDisabled={busy}
                >
                  <Plus aria-hidden="true" />
                </Button>
                <Button size="small" onPress={() => beginEdit(row.original)} isDisabled={busy}>
                  Edit quantity
                </Button>
              </>
            )}
          </div>
        ),
    },
    {
      accessorKey: 'unit_price',
      header: 'Unit price',
      size: 130,
      cell: ({ getValue }) => `$${Number(getValue()).toFixed(2)}`,
    },
    {
      accessorKey: 'total_item_price',
      header: 'Line total',
      size: 130,
      cell: ({ getValue }) => `$${Number(getValue()).toFixed(2)}`,
    },
    ...(order.status === 'delivered'
      ? [
          {
            id: 'received',
            header: 'Receipt',
            size: 200,
            cell: ({ row }) => (
              <div>
                <strong>
                  {row.original.quantity_received ?? 'Unavailable'} {row.original.unit}
                </strong>
                <p className={s.muted}>
                  {row.original.variance_status || 'No variance recorded'}
                  {row.original.variance_quantity != null
                    ? ` · ${row.original.variance_quantity}`
                    : ''}
                </p>
              </div>
            ),
          } as ColumnDef<PurchaseOrderItem>,
        ]
      : []),
    ...(draft
      ? [
          {
            id: 'remove',
            header: 'Remove',
            size: 100,
            enableSorting: false,
            enableColumnFilter: false,
            cell: ({ row }) => (
              <Button
                size="small"
                variant="danger"
                aria-label={`Remove ${row.original.ingredient_name}`}
                isDisabled={busy}
                onPress={() =>
                  removeItemMut.mutate({
                    order_id: order.order_id,
                    order_item_id: row.original.order_item_id,
                  })
                }
              >
                <Trash2 aria-hidden="true" />
              </Button>
            ),
          } as ColumnDef<PurchaseOrderItem>,
        ]
      : []),
  ];
  return (
    <Panel
      title={`PO #${order.order_id}`}
      description={getSupplierLabel(order.supplier_name, order.supplier_id)}
      actions={
        <Button iconOnly variant="ghost" aria-label="Close order workspace" onPress={onClose}>
          <X aria-hidden="true" />
        </Button>
      }
    >
      <div className={s.stack}>
        <div className={s.between}>
          <Badge tone={draft ? undefined : order.status === 'pending' ? 'warning' : 'success'}>
            {draft ? 'Draft' : order.status}
          </Badge>
          <Badge>{getOrderSourceLabel(order.review_context?.source_type)}</Badge>
        </div>
        <p className={s.muted}>
          Ordered {formatOrderDateLabel(order.order_date)} · Expected{' '}
          {order.expected_delivery_date
            ? formatOrderDateLabel(order.expected_delivery_date)
            : 'Not set'}
          {order.actual_delivery_date
            ? ` · Received ${formatOrderDateLabel(order.actual_delivery_date)}`
            : ''}
        </p>
        <DataTable
          label={`PO ${order.order_id} lines`}
          data={order.items}
          columns={columns}
          getRowId={item => String(item.order_item_id)}
          emptyMessage="No lines in this draft yet."
          search={false}
          filterable={false}
        />
        {draft && (
          <form
            className={s.stack}
            onSubmit={event => {
              event.preventDefault();
              if (!busy) addItem();
            }}
          >
            <h3>Add a line</h3>
            <div className={s.formGrid}>
              <ComboBoxField
                label="Ingredient"
                value={selIngredient ? String(selIngredient.ingredient_id) : null}
                onChange={value =>
                  setSelIngredient(
                    ingredientNames.find(item => item.ingredient_id === Number(value)) || null
                  )
                }
                options={ingredientNames.map(item => ({
                  id: String(item.ingredient_id),
                  label: item.ingredient_name,
                }))}
                disabled={busy}
              />
              <Field
                label="Qty"
                value={qty}
                inputMode="decimal"
                onChange={event => setQty(event.target.value)}
                disabled={busy}
              />
              <Field
                label="Unit"
                value={unit}
                onChange={event => setUnit(event.target.value)}
                disabled={busy}
              />
              <Field
                label="Unit Price"
                value={price}
                inputMode="decimal"
                onChange={event => setPrice(event.target.value)}
                disabled={busy}
              />
            </div>
            <div>
              <Button type="submit" pending={addItemMut.isPending} isDisabled={busy}>
                Add Item
              </Button>
            </div>
          </form>
        )}
        <div className={s.between}>
          <span className={s.muted}>{order.items.length} lines</span>
          <strong className={s.statValue}>${total.toFixed(2)}</strong>
        </div>
        {order.notes && <p className={s.muted}>{order.notes}</p>}
        <details className={s.details}>
          <summary>Why this order exists</summary>
          <div className={s.stack}>
            {order.review_context?.explanation_items?.length ? (
              order.review_context.explanation_items.map(item => (
                <ReorderExplanation
                  key={`${item.supplier_id}-${item.ingredient_id}`}
                  name={item.ingredient_name}
                  explanation={item.explanation}
                />
              ))
            ) : (
              <p className={s.muted}>
                {getExplanationEmptyState(order.review_context?.source_type)}
              </p>
            )}
          </div>
        </details>
        <div className={s.between}>
          {draft && (
            <Button
              variant="danger"
              onPress={() => {
                deleteOrderMut.reset?.();
                setConfirmDeleteDraft(true);
              }}
              isDisabled={busy}
            >
              <Trash2 aria-hidden="true" />
              Delete draft
            </Button>
          )}
          {draft && (
            <Button
              variant="primary"
              pending={updateStatusMut.isPending}
              isDisabled={busy}
              onPress={() =>
                updateStatusMut.mutate({ order_id: order.order_id, status: 'pending' })
              }
            >
              {updateStatusMut.isPending ? 'Submitting...' : 'Submit Draft'}
            </Button>
          )}
          {order.status === 'pending' && (
            <Button variant="primary" onPress={() => onReceive(order)}>
              Receive order
            </Button>
          )}
        </div>
        <ModalDialog
          open={confirmDeleteDraft}
          onClose={() => setConfirmDeleteDraft(false)}
          title={`Delete draft PO #${order.order_id}?`}
          pending={deleteOrderMut.isPending}
          actions={
            <>
              <Button
                onPress={() => setConfirmDeleteDraft(false)}
                isDisabled={deleteOrderMut.isPending}
              >
                Keep draft
              </Button>
              <Button
                variant="danger"
                pending={deleteOrderMut.isPending}
                onPress={() => deleteOrderMut.mutate(order.order_id)}
              >
                Delete draft permanently
              </Button>
            </>
          }
        >
          <p className={s.muted}>
            This removes the scratch draft and its lines. Submitted and delivered orders are
            retained.
          </p>
          {actions.deleteError && <Notice tone="error">{actions.deleteError}</Notice>}
        </ModalDialog>
      </div>
    </Panel>
  );
}
