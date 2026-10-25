import type {
  PurchaseOrder,
  PurchaseOrderReceiptRequest,
  PurchaseOrderReceiptSummary,
} from '../../interfaces/inventory';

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

function today() {
  const current = new Date();
  return `${current.getFullYear()}-${String(current.getMonth() + 1).padStart(2, '0')}-${String(current.getDate()).padStart(2, '0')}`;
}

export function receiptDraftFor(order: PurchaseOrder, deliveryDate = today()): ReceiptDraft {
  return {
    orderId: order.order_id,
    deliveryDate: order.actual_delivery_date || deliveryDate,
    items: order.items.map(item => ({
      order_item_id: item.order_item_id,
      ingredient_name: item.ingredient_name,
      quantity_ordered: item.quantity_ordered,
      quantity_received: String(item.quantity_received ?? item.quantity_ordered),
      unit: item.unit,
    })),
  };
}

export function receiptPayload(draft: ReceiptDraft): PurchaseOrderReceiptRequest {
  if (!draft.items.length) throw new Error('The order has no lines to receive.');
  const seen = new Set<number>();
  const received_items = draft.items.map(item => {
    const quantity_received = Number(item.quantity_received);
    if (
      !Number.isInteger(item.order_item_id) ||
      item.order_item_id <= 0 ||
      seen.has(item.order_item_id) ||
      !Number.isFinite(quantity_received) ||
      quantity_received <= 0
    ) {
      throw new Error('Enter a valid received quantity for every line.');
    }
    seen.add(item.order_item_id);
    return { order_item_id: item.order_item_id, quantity_received };
  });
  return { actual_delivery_date: draft.deliveryDate || undefined, received_items };
}

export function formatReceiptSummary(summary: PurchaseOrderReceiptSummary): string {
  if (summary.receipt_mode === 'already_received') {
    return `PO #${summary.order_id} was already received on ${summary.actual_delivery_date}.`;
  }
  if (summary.receipt_mode === 'resumed') {
    return `PO #${summary.order_id} resumed receipt: ${summary.newly_received_item_count} new, ${summary.already_received_item_count} already received.`;
  }
  return `PO #${summary.order_id} received: ${summary.newly_received_item_count} item(s).`;
}
