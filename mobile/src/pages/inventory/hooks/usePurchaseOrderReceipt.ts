import { useState } from 'react';
import type {
  PurchaseOrder,
  PurchaseOrderReceiptRequest,
  PurchaseOrderReceiptSummary,
} from '../../../interfaces/inventory';
import { ReceiptDraft, formatReceiptSummary, receiptDraftFor, receiptPayload } from '../receiving';

interface Options {
  receiveOrder: (args: {
    orderId: number;
    payload: PurchaseOrderReceiptRequest;
  }) => Promise<PurchaseOrderReceiptSummary>;
  notify: (message: string) => void;
  onReceived: () => void;
}

export function usePurchaseOrderReceipt({ receiveOrder, notify, onReceived }: Options) {
  const [receiptDraft, setReceiptDraft] = useState<ReceiptDraft | null>(null);
  const openReceiptModal = (order: PurchaseOrder) => setReceiptDraft(receiptDraftFor(order));
  const closeReceiptModal = () => setReceiptDraft(null);
  const setReceiptDeliveryDate = (deliveryDate: string) =>
    setReceiptDraft(previous => (previous ? { ...previous, deliveryDate } : previous));
  const updateReceiptDraftItem = (orderItemId: number, value: string) => {
    setReceiptDraft(previous =>
      previous
        ? {
            ...previous,
            items: previous.items.map(item =>
              item.order_item_id === orderItemId ? { ...item, quantity_received: value } : item
            ),
          }
        : previous
    );
  };
  const resetReceiptDraftToOrdered = () => {
    setReceiptDraft(previous =>
      previous
        ? {
            ...previous,
            items: previous.items.map(item => ({
              ...item,
              quantity_received: String(item.quantity_ordered),
            })),
          }
        : previous
    );
  };
  const handleReceiveOrder = async () => {
    if (!receiptDraft) return;
    let payload: PurchaseOrderReceiptRequest;
    try {
      payload = receiptPayload(receiptDraft);
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Invalid receipt.');
      return;
    }
    try {
      const result = await receiveOrder({ orderId: receiptDraft.orderId, payload });
      notify(formatReceiptSummary(result));
      onReceived();
      closeReceiptModal();
    } catch {
      notify('Failed to receive order.');
    }
  };
  return {
    receiptDraft,
    openReceiptModal,
    closeReceiptModal,
    setReceiptDeliveryDate,
    updateReceiptDraftItem,
    resetReceiptDraftToOrdered,
    handleReceiveOrder,
  };
}
