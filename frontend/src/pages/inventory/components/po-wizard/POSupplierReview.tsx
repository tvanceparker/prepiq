import type React from 'react';
import type { POSuggestionsResponse } from '../../../../interfaces/inventory';
import { Badge, Checkbox, Field, Notice } from '../../../../ui/controls';
import { EmptyState, Panel, workspaceStyles as s } from '../../../../ui/workspace';
import { getSupplierGroupKey } from '../../hooks/usePurchaseOrders';
import { getSupplierLabel, formatOrderDateLabel } from '../purchaseOrderPresentation';
import ReorderExplanation from '../ReorderExplanation';

export default function POSupplierReview({
  suggestions,
  selectedItems,
  setSelectedItems,
  disabled = false,
}: {
  suggestions: POSuggestionsResponse;
  selectedItems: Map<string, number>;
  setSelectedItems: React.Dispatch<React.SetStateAction<Map<string, number>>>;
  disabled?: boolean;
}) {
  const generated = suggestions.forecast_generated_at
    ? new Date(suggestions.forecast_generated_at)
    : null;
  const source = suggestions.forecast_source_type === 'eod' ? 'EOD' : 'On-demand';
  return (
    <div className={s.stack}>
      <div className={s.actions}>
        <Badge>{source} forecast</Badge>
        <Badge>
          {suggestions.forecast_authority === 'finalized_eod'
            ? 'Finalized EOD'
            : suggestions.forecast_authority === 'on_demand_preview'
              ? 'Preview'
              : 'Unavailable'}
        </Badge>
        <Badge tone={suggestions.forecast_status === 'ready' ? 'success' : 'warning'}>
          {suggestions.forecast_status}
        </Badge>
        {suggestions.forecast_confidence_score != null && (
          <Badge>{Math.round(suggestions.forecast_confidence_score * 100)}% confidence</Badge>
        )}
      </div>
      <p className={s.muted}>
        {suggestions.forecast_run_date
          ? `Business date ${formatOrderDateLabel(suggestions.forecast_run_date)}. `
          : ''}
        {generated && !Number.isNaN(generated.getTime())
          ? `Generated ${generated.toLocaleString()}. `
          : ''}
        {suggestions.forecast_reused ? 'Reused snapshot. ' : ''}
        {suggestions.forecast_stale ? 'Snapshot is stale.' : ''}
      </p>
      {(suggestions.forecast_status_message || suggestions.forecast_usage_message) && (
        <Notice
          tone={
            suggestions.forecast_usage_action === 'block'
              ? 'error'
              : suggestions.forecast_usage_action === 'review'
                ? 'warning'
                : 'info'
          }
        >
          {suggestions.forecast_status_message} {suggestions.forecast_usage_message}
        </Notice>
      )}
      {suggestions.suggestions.length ? (
        suggestions.suggestions.map(group => (
          <Panel
            key={getSupplierGroupKey(group.supplier_id)}
            title={getSupplierLabel(group.supplier_name, group.supplier_id)}
          >
            <div className={s.stack}>
              {group.items.map(item => {
                const key = `${getSupplierGroupKey(group.supplier_id)}-${item.ingredient_id}`;
                const selected = selectedItems.has(key);
                return (
                  <div key={key} className={s.stack}>
                    <div className={s.between}>
                      <Checkbox
                        selected={selected}
                        disabled={disabled || suggestions.forecast_usage_action === 'block'}
                        onChange={next =>
                          setSelectedItems(previous => {
                            const updated = new Map(previous);
                            if (next) updated.set(key, item.quantity_to_order);
                            else updated.delete(key);
                            return updated;
                          })
                        }
                      >
                        {item.ingredient_name}
                      </Checkbox>
                      <strong>
                        $
                        {(
                          (selectedItems.get(key) ?? item.quantity_to_order) * item.unit_price
                        ).toFixed(2)}
                      </strong>
                    </div>
                    <Field
                      label={`Quantity of ${item.ingredient_name} (${item.unit})`}
                      type="number"
                      min="0"
                      step="any"
                      value={selectedItems.get(key) ?? item.quantity_to_order}
                      disabled={
                        disabled || !selected || suggestions.forecast_usage_action === 'block'
                      }
                      onChange={event => {
                        const quantity = Number(event.target.value);
                        if (Number.isFinite(quantity) && quantity > 0)
                          setSelectedItems(previous => new Map(previous).set(key, quantity));
                      }}
                    />
                    <p className={s.muted}>
                      {item.packs_to_order} suggested packs · {item.pack_size} ×{' '}
                      {item.quantity_per_pack_item} {item.unit} per pack · {item.lead_time_days} day
                      lead
                      {item.expected_delivery_date
                        ? ` · Expected ${formatOrderDateLabel(item.expected_delivery_date)}`
                        : ''}
                    </p>
                    <details className={s.details}>
                      <summary>Reorder details for {item.ingredient_name}</summary>
                      <ReorderExplanation
                        name={item.ingredient_name}
                        explanation={item.explanation}
                      />
                    </details>
                  </div>
                );
              })}
            </div>
          </Panel>
        ))
      ) : (
        <EmptyState title="No reorder suggestions">
          Stock may cover this horizon, or the forecast may not have enough demand. Review the
          forecast status above.
        </EmptyState>
      )}
    </div>
  );
}
