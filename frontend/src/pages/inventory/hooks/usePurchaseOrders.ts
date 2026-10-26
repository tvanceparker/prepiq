import { useCallback, useMemo, useState } from 'react';
import dayjs from 'dayjs';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getPurchaseOrders,
  createPurchaseOrder,
  addItemToPurchaseOrder,
  updatePurchaseOrderItem,
  removeItemFromPurchaseOrder,
  deletePurchaseOrder,
  updatePurchaseOrderStatus,
  receivePurchaseOrder,
  getIngredientNames,
  generatePOSuggestions,
  createPOsFromSuggestions,
  getIngredientsStockLevels,
  getIngredientSuppliers,
  getLastEodDate,
} from '../../../api/inventory';
import type {
  PurchaseOrder,
  PurchaseOrderItem,
  PurchaseOrderCreate,
  PurchaseOrderReceiptRequest,
  PurchaseOrderReceiptSummary,
  PurchaseOrderStatus,
  IngredientName,
  POSuggestionsResponse,
  POSuggestionItem,
  IngredientStockLevel,
  IngredientSupplierOption,
} from '../../../interfaces/inventory';
import type { IngredientCartItem, WizardMode } from '../components/po-wizard';
import { physicalPackQuantity, supplierPackQuantity } from '../components/po-wizard/quantities';
import { getSupplierLabel, formatOrderDateLabel } from '../components/purchaseOrderPresentation';

export interface ReceiptDraft {
  orderId: number;
  deliveryDate: string;
  items: Array<{
    order_item_id: number;
    ingredient_name: string;
    quantity_ordered: number;
    quantity_received: string;
    unit: string;
  }>;
}

type QueueSection = { key: string; label: string; orders: PurchaseOrder[] };

type Severity = 'success' | 'info' | 'warning' | 'error';
interface PurchaseOrdersOptions {
  status: PurchaseOrderStatus;
  queueGroupMode?: 'supplier' | 'date';
  selectedOrderId: number | null;
  wizardOpen: boolean;
  wizardMode: WizardMode | null;
  selectedIngredientId?: number;
  horizonDays: number;
  useCachedForecast: boolean;
  orderNotes: string;
  onOrderClosed: (orderId: number) => void;
  onReceiptReceived: () => void;
  onDraftsCreated: () => void;
}

export const getSupplierGroupKey = (supplierId?: number | null) =>
  supplierId === null || supplierId === undefined ? 'unspecified' : String(supplierId);
export const getForecastSourceLabel = (data: POSuggestionsResponse) =>
  data.forecast_source_type === 'eod' ? 'EOD' : 'On-demand';

function errorMessage(error: unknown, fallback = 'Unable to save the purchase order.') {
  const candidate = error as { response?: { data?: { detail?: unknown } }; message?: unknown };
  const detail = candidate?.response?.data?.detail;
  return typeof detail === 'string'
    ? detail
    : typeof candidate?.message === 'string'
      ? candidate.message
      : fallback;
}

function formatReceiptSummary(summary: PurchaseOrderReceiptSummary): string {
  if (summary.receipt_mode === 'already_received') {
    return `PO #${summary.order_id} was already received on ${dayjs(summary.actual_delivery_date).format('MMM D, YYYY')}.`;
  }
  if (summary.receipt_mode === 'resumed') {
    return `PO #${summary.order_id} receipt resumed: ${summary.newly_received_item_count} new item(s), ${summary.already_received_item_count} already received.`;
  }
  return `PO #${summary.order_id} received: ${summary.newly_received_item_count} item(s) on ${dayjs(summary.actual_delivery_date).format('MMM D, YYYY')}.`;
}

export function usePurchaseOrders({
  status,
  selectedOrderId,
  wizardOpen,
  wizardMode,
  selectedIngredientId,
  queueGroupMode = 'supplier',
  horizonDays,
  useCachedForecast,
  orderNotes,
  onOrderClosed,
  onReceiptReceived,
  onDraftsCreated,
}: PurchaseOrdersOptions) {
  const qc = useQueryClient();
  const [suggestions, setSuggestions] = useState<POSuggestionsResponse | null>(null);
  const [selectedItems, setSelectedItems] = useState<Map<string, number>>(new Map());
  const [ingredientCart, setIngredientCart] = useState<IngredientCartItem[]>([]);
  const [snackbar, setSnackbar] = useState<{ open: boolean; message: string; severity: Severity }>({
    open: false,
    message: '',
    severity: 'success',
  });
  const showToast = useCallback(
    (message: string, severity: Severity = 'success') =>
      setSnackbar({ open: true, message, severity }),
    []
  );

  async function refreshOrders() {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['purchase_orders'] }),
      qc.invalidateQueries({ queryKey: ['ingredients_stock_levels'] }),
      qc.invalidateQueries({ queryKey: ['prep', 'recommendations'] }),
    ]);
  }
  async function refreshStock() {
    await Promise.all([
      refreshOrders(),
      qc.invalidateQueries({ queryKey: ['inventory'] }),
      qc.invalidateQueries({ queryKey: ['alerts'] }),
      qc.invalidateQueries({ queryKey: ['activeAlertCount'] }),
    ]);
  }

  // Queries
  const { data: ingredientNames = [] } = useQuery<IngredientName[]>({
    queryKey: ['ingredient_names'],
    queryFn: getIngredientNames,
  });

  const {
    data: orders = [],
    isLoading,
    error: ordersError,
    refetch: reloadOrders,
  } = useQuery<PurchaseOrder[]>({
    queryKey: ['purchase_orders', status],
    queryFn: () => getPurchaseOrders({ status }),
  });

  const {
    data: cartOrders = [],
    isLoading: cartLoading,
    isError: cartError,
  } = useQuery<PurchaseOrder[]>({
    queryKey: ['purchase_orders', 'cart'],
    queryFn: () => getPurchaseOrders({ status: 'cart' }),
  });

  const {
    data: pendingOrders = [],
    isLoading: pendingLoading,
    isError: pendingError,
  } = useQuery<PurchaseOrder[]>({
    queryKey: ['purchase_orders', 'pending'],
    queryFn: () => getPurchaseOrders({ status: 'pending' }),
  });

  const {
    data: deliveredOrders = [],
    isLoading: deliveredLoading,
    isError: deliveredError,
  } = useQuery<PurchaseOrder[]>({
    queryKey: ['purchase_orders', 'delivered'],
    queryFn: () => getPurchaseOrders({ status: 'delivered' }),
  });

  const {
    data: stockLevels = [],
    isLoading: stockLoading,
    error: stockError,
    refetch: reloadStock,
  } = useQuery<IngredientStockLevel[]>({
    queryKey: ['ingredients_stock_levels'],
    queryFn: getIngredientsStockLevels,
    enabled: wizardOpen && wizardMode === 'ingredient',
  });

  const { data: lastEodData, error: lastEodError } = useQuery({
    queryKey: ['last_eod_date'],
    queryFn: getLastEodDate,
    enabled: wizardOpen && wizardMode === 'supplier',
  });

  const {
    data: ingredientSuppliers = [],
    isLoading: suppliersLoading,
    error: suppliersError,
    refetch: reloadSuppliers,
  } = useQuery<IngredientSupplierOption[]>({
    queryKey: ['ingredient_suppliers', selectedIngredientId],
    queryFn: () => getIngredientSuppliers(selectedIngredientId!),
    enabled: !!selectedIngredientId && wizardOpen && wizardMode === 'ingredient',
  });

  // Mutations
  const addItemMut = useMutation({
    mutationFn: (args: { order_id: number; item: Partial<PurchaseOrderItem> }) =>
      addItemToPurchaseOrder(args.order_id, args.item),
    onError: error => showToast(errorMessage(error), 'error'),
    onSuccess: async () => {
      await refreshOrders();
      showToast('Item added.');
    },
  });

  const removeItemMut = useMutation({
    mutationFn: (args: { order_id: number; order_item_id: number }) =>
      removeItemFromPurchaseOrder(args.order_id, args.order_item_id),
    onError: error => showToast(errorMessage(error), 'error'),
    onSuccess: async () => {
      await refreshOrders();
      showToast('Item removed.', 'info');
    },
  });

  const updateItemMut = useMutation({
    mutationFn: (args: {
      order_id: number;
      order_item_id: number;
      updates: Partial<PurchaseOrderItem>;
    }) => updatePurchaseOrderItem(args.order_id, args.order_item_id, args.updates),
    onError: error => showToast(errorMessage(error), 'error'),
    onSuccess: async () => {
      await refreshOrders();
      showToast('Item updated.');
    },
  });

  const deleteOrderMut = useMutation({
    mutationFn: (orderId: number) => deletePurchaseOrder(orderId),
    onSuccess: async data => {
      await refreshOrders();
      onOrderClosed(data.order_id);
      showToast(data.message, 'info');
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || err?.message || 'Failed to delete draft', 'error');
    },
  });

  const updateStatusMut = useMutation({
    mutationFn: (args: { order_id: number; status: PurchaseOrderStatus }) => {
      if (args.status === 'delivered') {
        return receivePurchaseOrder(args.order_id);
      }
      return updatePurchaseOrderStatus(args.order_id, args.status);
    },
    onSuccess: async data => {
      await refreshOrders();
      onOrderClosed(data.order_id);
      if (data && typeof data === 'object' && 'receipt_mode' in data) {
        await refreshStock();
        showToast(formatReceiptSummary(data as PurchaseOrderReceiptSummary), 'info');
        return;
      }
      if (
        data &&
        typeof data === 'object' &&
        'expected_delivery_refreshed' in data &&
        data.expected_delivery_refreshed &&
        data.expected_delivery_date
      ) {
        showToast(
          `Order submitted. Expected delivery refreshed to ${dayjs(data.expected_delivery_date).format('MMM D, YYYY')}.`,
          'info'
        );
        return;
      }
      showToast('Order status updated.');
    },
    onError: error => showToast(errorMessage(error), 'error'),
  });

  const receiveOrderMut = useMutation({
    mutationFn: (args: { order_id: number; payload: PurchaseOrderReceiptRequest }) =>
      receivePurchaseOrder(args.order_id, args.payload),
    onSuccess: async data => {
      await refreshStock();
      onReceiptReceived();
      showToast(formatReceiptSummary(data), 'info');
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || err?.message || 'Failed to receive order', 'error');
    },
  });

  const generateMut = useMutation({
    mutationFn: (options?: { horizonDaysOverride?: number; useCachedForecastOverride?: boolean }) =>
      generatePOSuggestions(
        options?.horizonDaysOverride ?? horizonDays,
        options?.useCachedForecastOverride ?? useCachedForecast
      ),
    onSuccess: (data: POSuggestionsResponse) => {
      setSuggestions(data);
      const allItems = new Map<string, number>();
      data.all_items.forEach(item => {
        allItems.set(
          `${getSupplierGroupKey(item.supplier_id)}-${item.ingredient_id}`,
          item.quantity_to_order
        );
      });
      setSelectedItems(allItems);
      if (data.all_items.length === 0) {
        showToast(
          data.forecast_status_message ||
            `No reorder suggestions were generated from the ${getForecastSourceLabel(data)} forecast.`,
          data.forecast_status === 'failed' ? 'warning' : 'info'
        );
        return;
      }
      showToast(
        `${data.forecast_status_message ? `${data.forecast_status_message} ` : ''}Generated ${data.all_items.length} suggestion${data.all_items.length === 1 ? '' : 's'} across ${data.suggestions.length} supplier${data.suggestions.length === 1 ? '' : 's'} using the ${getForecastSourceLabel(data)} forecast.`,
        data.forecast_status === 'ready' ? 'success' : 'warning'
      );
    },
    onError: (err: any) => {
      showToast(
        err?.response?.data?.detail || err?.message || 'Failed to generate suggestions',
        'error'
      );
    },
  });

  const createFromSuggestionsMut = useMutation({
    mutationFn: () => {
      const selectedItemsList: POSuggestionItem[] = [];
      suggestions?.all_items.forEach(item => {
        const key = `${getSupplierGroupKey(item.supplier_id)}-${item.ingredient_id}`;
        if (selectedItems.has(key)) {
          selectedItemsList.push({
            ...item,
            quantity_to_order: selectedItems.get(key) ?? item.quantity_to_order,
          });
        }
      });
      return createPOsFromSuggestions(selectedItemsList, orderNotes || undefined);
    },
    onSuccess: async data => {
      await refreshOrders();
      showToast(`Created ${data.length} draft order(s)!`);
      onDraftsCreated();
    },
    onError: (err: any) => {
      showToast(err?.response?.data?.detail || err?.message || 'Failed to create orders', 'error');
    },
  });

  const createIngredientOrdersMut = useMutation({
    mutationFn: async () => {
      if (!ingredientCart.length) throw new Error('Add at least one ingredient before saving.');
      const grouped = new Map<number, IngredientCartItem[]>();
      for (const item of ingredientCart) {
        // Validate the whole cart before creating the first supplier order.
        if (
          [
            item.supplier.pack_size,
            item.supplier.quantity_per_pack_item,
            physicalPackQuantity(item),
          ].some(quantity => !Number.isFinite(quantity) || quantity <= 0)
        ) {
          throw new Error('Pack quantities must be finite and positive.');
        }
        if (!Number.isInteger(item.qtyPacks) || item.qtyPacks < 1) {
          throw new Error('Enter a positive whole number of packs.');
        }
        if (!Number.isFinite(item.supplier.unit_price) || item.supplier.unit_price < 0) {
          throw new Error('Unit prices must be finite and nonnegative.');
        }
        grouped.set(item.supplier.supplier_id, [
          ...(grouped.get(item.supplier.supplier_id) || []),
          item,
        ]);
      }
      let createdCount = 0;
      try {
        for (const [supplierId, items] of grouped) {
          const payload: PurchaseOrderCreate = {
            supplier_id: supplierId,
            expected_delivery_date: dayjs()
              .add(Math.max(...items.map(item => item.supplier.lead_time_days)), 'day')
              .format('YYYY-MM-DD'),
            notes: orderNotes || undefined,
            items: items.map(item => ({
              ingredient_id: item.ingredient.ingredient_id,
              ingredient_supplier_id: item.supplier.ingredient_supplier_id,
              quantity_ordered: physicalPackQuantity(item),
              pack_quantity: supplierPackQuantity(item.supplier),
              pack_count: item.qtyPacks,
              unit: item.supplier.unit,
              unit_price: item.supplier.unit_price,
            })),
          };
          await createPurchaseOrder(payload);
          createdCount++;
          // Requests commit separately. Preserve only unsaved groups if a later supplier fails.
          setIngredientCart(current =>
            current.filter(item => item.supplier.supplier_id !== supplierId)
          );
        }
      } catch (error) {
        if (createdCount) {
          throw new Error(
            `${errorMessage(error)} ${createdCount} supplier draft(s) were saved; retry only the suppliers remaining in this cart.`
          );
        }
        throw error;
      } finally {
        await refreshOrders();
      }
      return createdCount;
    },
    onSuccess: count => {
      showToast(`Created ${count} draft order${count === 1 ? '' : 's'}!`);
      onDraftsCreated();
    },
    onError: error =>
      showToast(
        errorMessage(error, 'Failed to create order(s). Unsaved suppliers remain in the draft.'),
        'error'
      ),
  });

  function submitReceipt(draft: ReceiptDraft | null) {
    if (!draft || receiveOrderMut.isPending) return;
    const receivedItems = draft.items.map(item => ({
      order_item_id: item.order_item_id,
      quantity_received: Number(item.quantity_received),
    }));
    if (
      !receivedItems.length ||
      receivedItems.some(
        item => !Number.isFinite(item.quantity_received) || item.quantity_received <= 0
      )
    ) {
      showToast('Enter a valid received quantity for every line.', 'warning');
      return;
    }
    receiveOrderMut.mutate({
      order_id: draft.orderId,
      payload: {
        actual_delivery_date: draft.deliveryDate || undefined,
        received_items: receivedItems,
      },
    });
  }

  const upsertIngredientCartItem = useCallback(
    (item: IngredientCartItem) => {
      setIngredientCart(prev => {
        const next = [...prev];
        const idx = next.findIndex(
          i =>
            i.ingredient.ingredient_id === item.ingredient.ingredient_id &&
            i.supplier.supplier_id === item.supplier.supplier_id
        );
        if (idx >= 0) {
          next[idx] = { ...next[idx], qtyPacks: next[idx].qtyPacks + item.qtyPacks };
        } else {
          next.push(item);
        }
        return next;
      });
    },
    [setIngredientCart]
  );

  const updateCartItemQty = useCallback(
    (ingredientId: number, supplierId: number, qtyPacks: number) => {
      setIngredientCart(prev =>
        prev.map(item => {
          if (
            item.ingredient.ingredient_id === ingredientId &&
            item.supplier.supplier_id === supplierId
          ) {
            return { ...item, qtyPacks: Math.max(1, Math.floor(qtyPacks) || 1) };
          }
          return item;
        })
      );
    },
    [setIngredientCart]
  );

  const removeCartItem = useCallback(
    (ingredientId: number, supplierId: number) => {
      setIngredientCart(prev =>
        prev.filter(
          item =>
            !(
              item.ingredient.ingredient_id === ingredientId &&
              item.supplier.supplier_id === supplierId
            )
        )
      );
    },
    [setIngredientCart]
  );

  const updateSuggestedItemQty = useCallback(
    (supplierId: number, ingredientId: number, quantity: number) => {
      setSelectedItems(prev => {
        const next = new Map(prev);
        const key = `${getSupplierGroupKey(supplierId)}-${ingredientId}`;
        if (!next.has(key)) return next;
        next.set(key, Math.max(1, quantity));
        return next;
      });
    },
    [setSelectedItems]
  );

  const removeSuggestedItem = useCallback(
    (supplierId: number, ingredientId: number) => {
      setSelectedItems(prev => {
        const next = new Map(prev);
        next.delete(`${getSupplierGroupKey(supplierId)}-${ingredientId}`);
        return next;
      });
    },
    [setSelectedItems]
  );

  // Calculate totals for review
  const reviewTotals = useMemo(() => {
    if (!suggestions) return { itemCount: 0, total: 0, supplierCount: 0 };
    let total = 0,
      itemCount = 0;
    const supplierSet = new Set<string>();
    suggestions.all_items.forEach(item => {
      const key = `${getSupplierGroupKey(item.supplier_id)}-${item.ingredient_id}`;
      if (selectedItems.has(key)) {
        total += (selectedItems.get(key) || item.quantity_to_order) * item.unit_price;
        itemCount++;
        supplierSet.add(getSupplierGroupKey(item.supplier_id));
      }
    });
    return { itemCount, total, supplierCount: supplierSet.size };
  }, [suggestions, selectedItems]);

  const supplierSidebarGroups = useMemo(() => {
    if (!suggestions) return [];

    return suggestions.suggestions
      .map(group => {
        const items = group.items
          .filter(item =>
            selectedItems.has(`${getSupplierGroupKey(group.supplier_id)}-${item.ingredient_id}`)
          )
          .map(item => {
            const key = `${getSupplierGroupKey(group.supplier_id)}-${item.ingredient_id}`;
            const quantity = selectedItems.get(key) || item.quantity_to_order;
            return {
              key,
              ingredientId: item.ingredient_id,
              ingredientName: item.ingredient_name,
              quantity,
              unit: item.unit,
              lineTotal: quantity * item.unit_price,
              unitPrice: item.unit_price,
            };
          });

        return {
          supplierId: group.supplier_id,
          supplierName: getSupplierLabel(group.supplier_name, group.supplier_id),
          items,
          total: items.reduce((sum, item) => sum + item.lineTotal, 0),
        };
      })
      .filter(group => group.items.length > 0);
  }, [suggestions, selectedItems]);

  const ingredientCartTotals = useMemo(() => {
    const supplierSet = new Set<number>();
    let total = 0;
    let itemCount = 0;
    ingredientCart.forEach(item => {
      supplierSet.add(item.supplier.supplier_id);
      itemCount += 1;
      total += physicalPackQuantity(item) * item.supplier.unit_price;
    });
    return { itemCount, total, supplierCount: supplierSet.size };
  }, [ingredientCart]);

  const ingredientSidebarGroups = useMemo(() => {
    const map = new Map<
      number,
      {
        supplierId: number;
        supplierName: string;
        leadTime: number;
        items: Array<{
          ingredientId: number;
          ingredientName: string;
          quantity: number;
          packSize: number;
          packUnit: string;
          lineTotal: number;
          supplierId: number;
        }>;
      }
    >();

    ingredientCart.forEach(item => {
      if (!map.has(item.supplier.supplier_id)) {
        map.set(item.supplier.supplier_id, {
          supplierId: item.supplier.supplier_id,
          supplierName: item.supplier.supplier_name,
          leadTime: item.supplier.lead_time_days,
          items: [],
        });
      }

      map.get(item.supplier.supplier_id)!.items.push({
        ingredientId: item.ingredient.ingredient_id,
        ingredientName: item.ingredient.ingredient_name,
        quantity: item.qtyPacks,
        packSize: supplierPackQuantity(item.supplier),
        packUnit: item.supplier.pack_unit,
        lineTotal: physicalPackQuantity(item) * item.supplier.unit_price,
        supplierId: item.supplier.supplier_id,
      });
    });

    return Array.from(map.values());
  }, [ingredientCart]);

  // Order list grouping
  const groupedBySupplier = useMemo<QueueSection[]>(() => {
    const map = new Map<string, QueueSection>();
    orders.forEach(po => {
      const label = getSupplierLabel(po.supplier_name, po.supplier_id);
      const key = `supplier:${po.supplier_id ?? label}`;
      const existing = map.get(key);
      if (existing) {
        existing.orders.push(po);
        return;
      }

      map.set(key, {
        key,
        label,
        orders: [po],
      });
    });
    return Array.from(map.values());
  }, [orders]);

  const groupedByDate = useMemo<QueueSection[]>(() => {
    const map = new Map<string, QueueSection>();
    orders.forEach(po => {
      const dateKey = dayjs(po.order_date).format('YYYY-MM-DD');
      const key = `date:${dateKey}`;
      const existing = map.get(key);
      if (existing) {
        existing.orders.push(po);
        return;
      }

      map.set(key, {
        key,
        label: formatOrderDateLabel(po.order_date),
        orders: [po],
      });
    });

    return Array.from(map.values()).sort((left, right) => {
      const leftDate = left.key.replace('date:', '');
      const rightDate = right.key.replace('date:', '');
      return dayjs(rightDate).valueOf() - dayjs(leftDate).valueOf();
    });
  }, [orders]);

  const queueSections = useMemo(
    () => (queueGroupMode === 'supplier' ? groupedBySupplier : groupedByDate),
    [groupedByDate, groupedBySupplier, queueGroupMode]
  );

  const queueHelperText = useMemo(() => {
    if (queueGroupMode === 'supplier') {
      if (status === 'cart') {
        return 'Open a draft workspace, adjust lines, or remove a scratch draft entirely.';
      }
      if (status === 'pending') {
        return 'Pending orders stay grouped by supplier until they are received.';
      }
      return 'Delivered orders remain available as a receipt and review ledger.';
    }

    if (status === 'cart') {
      return 'Browse draft workspaces by order date while the selected draft stays open on the right.';
    }
    if (status === 'pending') {
      return 'Browse pending orders by order date, then open one on the right before receiving it.';
    }
    return 'Browse delivered orders by order date and review their original context on the right.';
  }, [queueGroupMode, status]);

  return {
    ingredientNames,
    orders,
    isLoading,
    ordersError,
    reloadOrders,
    selectedOrder: orders.find(order => order.order_id === selectedOrderId) || null,
    orderCountsByStatus: {
      cart: cartOrders.length,
      pending: pendingOrders.length,
      delivered: deliveredOrders.length,
    },
    orderCountsUnavailable:
      cartLoading ||
      pendingLoading ||
      deliveredLoading ||
      cartError ||
      pendingError ||
      deliveredError,
    orderCountsError: cartError || pendingError || deliveredError,
    stockLevels,
    stockLoading,
    stockError,
    reloadStock,
    suppliersError,
    reloadSuppliers,
    lastEodError,
    lastEodData,
    ingredientSuppliers,
    suppliersLoading,
    suggestions,
    setSuggestions,
    selectedItems,
    setSelectedItems,
    ingredientCart,
    setIngredientCart,
    snackbar,
    setSnackbar,
    showToast,
    submitReceipt,
    reviewTotals,
    supplierSidebarGroups,
    ingredientCartTotals,
    ingredientSidebarGroups,
    queueSections,
    queueHelperText,
    upsertIngredientCartItem,
    updateCartItemQty,
    removeCartItem,
    updateSuggestedItemQty,
    removeSuggestedItem,
    addItemMut,
    removeItemMut,
    updateItemMut,
    deleteOrderMut,
    deleteError: deleteOrderMut.error
      ? errorMessage(deleteOrderMut.error, 'The draft could not be deleted.')
      : null,
    updateStatusMut,
    receiveOrderMut,
    receiptError: receiveOrderMut.error
      ? errorMessage(receiveOrderMut.error, 'The receipt could not be saved.')
      : null,
    previewError: generateMut.error
      ? errorMessage(generateMut.error, 'Suggestions could not be generated.')
      : null,
    creationError:
      createIngredientOrdersMut.error || createFromSuggestionsMut.error
        ? errorMessage(
            createIngredientOrdersMut.error || createFromSuggestionsMut.error,
            'Draft orders could not be saved.'
          )
        : null,
    generateMut,
    createFromSuggestionsMut,
    createIngredientOrdersMut,
  };
}

export type PurchaseOrdersActions = ReturnType<typeof usePurchaseOrders>;
