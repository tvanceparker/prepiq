import type { POReorderExplanation } from '../../../interfaces/inventory';
import { Notice } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import {
  formatExplanationValue as value,
  formatSelectionRule,
  getReviewItemWarnings,
} from './purchaseOrderPresentation';

export default function ReorderExplanation({
  name,
  explanation,
}: {
  name: string;
  explanation?: POReorderExplanation | null;
}) {
  const warnings = getReviewItemWarnings(explanation);
  return (
    <div className={s.stack}>
      <h3>{name}</h3>
      {explanation ? (
        <>
          <p className={s.muted}>{explanation.summary}</p>
          <dl className={s.formGrid}>
            <div>
              <dt className={s.muted}>Current stock / reorder point</dt>
              <dd>
                {value(explanation.why_reorder.current_stock)} /{' '}
                {value(explanation.why_reorder.reorder_point)}{' '}
                {explanation.why_reorder.current_unit}
              </dd>
            </div>
            <div>
              <dt className={s.muted}>Lead / shelf / safety demand</dt>
              <dd>
                {value(explanation.why_reorder.lead_demand)} /{' '}
                {value(explanation.why_reorder.shelf_demand)} /{' '}
                {value(explanation.why_reorder.safety_stock)}
              </dd>
            </div>
            <div>
              <dt className={s.muted}>Reorder target</dt>
              <dd>{value(explanation.why_reorder.reorder_target)}</dd>
            </div>
            <div>
              <dt className={s.muted}>Supplier rule</dt>
              <dd>
                {explanation.supplier_factors.selected_supplier} ·{' '}
                {formatSelectionRule(explanation.supplier_factors.selection_rule)}
              </dd>
            </div>
            <div>
              <dt className={s.muted}>ABC adjustment / minimum order</dt>
              <dd>
                {explanation.policy_factors.abc_class} ×{' '}
                {value(explanation.policy_factors.abc_multiplier)} /{' '}
                {value(explanation.policy_factors.moq_floor)}
              </dd>
            </div>
            <div>
              <dt className={s.muted}>Pack rounding</dt>
              <dd>
                {value(explanation.quantity_factors.packs_to_order)} ×{' '}
                {value(explanation.quantity_factors.quantity_per_pack)} ={' '}
                {value(explanation.quantity_factors.total_quantity_ordered)}{' '}
                {explanation.quantity_factors.supplier_unit}
              </dd>
            </div>
          </dl>
          {warnings.length > 0 && (
            <Notice tone="warning">Assumptions: {warnings.join('; ')}.</Notice>
          )}
        </>
      ) : (
        <p className={s.muted}>No persisted reorder explanation is available for this item.</p>
      )}
    </div>
  );
}
