import dayjs from 'dayjs';
import type { PurchaseOrder } from '../../../interfaces/inventory';

export const formatExplanationValue = (value: number | null | undefined) => {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return 'n/a';
  }
  return Number.isInteger(value) ? String(value) : Number(value).toFixed(2);
};

export const formatOrderDateLabel = (value: string | Date) => dayjs(value).format('MMM D, YYYY');

export const formatSelectionRule = (rule?: string | null) => {
  if (rule === 'preferred_lowest_priority') {
    return 'preferred supplier rule';
  }
  if (rule === 'preferred_best_cadence') {
    return 'preferred supplier with best cadence';
  }
  if (rule === 'fallback_lowest_priority') {
    return 'fallback to lowest supplier priority';
  }
  if (rule === 'fallback_best_cadence') {
    return 'fallback to best delivery cadence';
  }
  return rule || 'supplier rule';
};

export const getOrderSourceLabel = (sourceType?: 'manual' | 'suggestion' | 'eod_auto' | null) => {
  if (sourceType === 'eod_auto') {
    return 'EOD draft';
  }
  if (sourceType === 'suggestion') {
    return 'Reorder draft';
  }
  return 'Manual order';
};

export const getExplanationEmptyState = (
  sourceType?: 'manual' | 'suggestion' | 'eod_auto' | null
) => {
  if (sourceType === 'manual') {
    return 'This order was built manually, so no reorder explanation was captured.';
  }
  if (sourceType === 'eod_auto') {
    return 'No persisted reorder explanation is available for this EOD-created draft.';
  }
  if (sourceType === 'suggestion') {
    return 'No persisted reorder explanation is available for this reorder draft.';
  }
  return 'No explanation available for this order yet.';
};

export const getSupplierLabel = (supplierName?: string | null, supplierId?: number | null) => {
  if (supplierName) {
    return supplierName;
  }
  if (supplierId === null || supplierId === undefined) {
    return 'Unspecified supplier';
  }
  return `Supplier ${supplierId}`;
};

export const getReviewItemWarnings = (
  explanation?: PurchaseOrder['review_context'] extends { explanation_items: infer T }
    ? T extends Array<infer U>
      ? U extends { explanation?: infer E | null }
        ? E
        : never
      : never
    : never
) => {
  const flags = explanation?.assumption_flags;
  if (!flags) {
    return [] as string[];
  }

  const warnings: string[] = [];
  if (flags.lead_time_source !== 'supplier') warnings.push('lead time fallback');
  if (flags.moq_source !== 'supplier') warnings.push('MOQ fallback');
  if (flags.shelf_life_source === 'missing_assumed_zero') warnings.push('shelf life assumed 0');
  if (!['inventory_summary', 'usable_lot_projection'].includes(flags.inventory_source)) {
    warnings.push('inventory fallback');
  }
  if (flags.unit_conversion_fallback) warnings.push('unit conversion fallback');
  if (flags.pricing_missing) warnings.push('pricing missing');
  if (flags.abc_defaulted) warnings.push('ABC defaulted to C');
  if (flags.coverage_capped_by_shelf_life) warnings.push('coverage capped by shelf life');
  if (flags.policy_inferred) warnings.push('policy inferred');
  if (flags.cadence_warnings?.length) warnings.push('cadence fallback');
  if (flags.inventory_conversion_fallback) warnings.push('lot unit conversion fallback');
  return warnings;
};
