import { Checkbox, Field, SelectField } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
const numbers = [
  ['cost_per_unit', 'Cost per Unit', '0.01'],
  ['lead_time_days', 'Lead Time (days)', '1'],
  ['shelf_life_days', 'Shelf Life (days)', '1'],
  ['spoilage_rate', 'Spoilage Rate', '0.01'],
  ['min_order_quantity', 'Min Order Quantity', '1'],
  ['supplier_priority', 'Supplier Priority', '1'],
  ['pack_size', 'Pack Size', '1'],
  ['quantity_per_pack_item', 'Quantity per Pack Item', '0.000001'],
  ['review_period_days', 'Review Period (days)', '1'],
  ['cadence_confidence_score', 'Cadence Confidence', '0.01'],
];
export default function SupplierOfferFields({
  value,
  onChange,
  disabled = false,
}: {
  value: Record<string, any>;
  onChange: (field: string, value: any) => void;
  disabled?: boolean;
}) {
  return (
    <div className={s.stack}>
      <div className={s.formGrid}>
        <Field
          label="Supplier unit"
          value={value.unit || ''}
          onChange={event => onChange('unit', event.target.value)}
          disabled={disabled}
        />
        {numbers.map(([key, label, step]) => (
          <Field
            key={key}
            label={label}
            type="number"
            min="0"
            step={step}
            value={value[key] ?? ''}
            onChange={event => onChange(key, event.target.value)}
            disabled={disabled}
          />
        ))}
        <SelectField
          label="Order Schedule"
          value={value.order_schedule_type || 'unset'}
          onChange={next => onChange('order_schedule_type', next === 'unset' ? null : next)}
          disabled={disabled}
          options={[
            { id: 'unset', label: 'Unset' },
            { id: 'ad_hoc', label: 'Ad hoc' },
            { id: 'fixed_days_of_week', label: 'Fixed days of week' },
            { id: 'every_n_days', label: 'Every N days' },
          ]}
        />
        <Field
          label="Cadence Anchor Date"
          type="date"
          value={value.order_schedule_anchor_date || ''}
          onChange={event => onChange('order_schedule_anchor_date', event.target.value || null)}
          disabled={disabled}
        />
        <Field
          label="Allowed Order Days"
          help="Comma-separated weekdays, for example mon, wed, fri."
          value={
            Array.isArray(value.allowed_order_days)
              ? value.allowed_order_days.join(', ')
              : value.allowed_order_days || ''
          }
          onChange={event => onChange('allowed_order_days', event.target.value)}
          disabled={disabled}
        />
        <Field
          label="Allowed Delivery Days"
          value={
            Array.isArray(value.allowed_delivery_days)
              ? value.allowed_delivery_days.join(', ')
              : value.allowed_delivery_days || ''
          }
          onChange={event => onChange('allowed_delivery_days', event.target.value)}
          disabled={disabled}
        />
        <SelectField
          label="Cadence Source"
          value={value.cadence_source || 'unset'}
          onChange={next => onChange('cadence_source', next === 'unset' ? null : next)}
          disabled={disabled}
          options={[
            { id: 'unset', label: 'Unset' },
            ...['manual', 'inferred', 'default'].map(id => ({ id, label: id })),
          ]}
        />
      </div>
      <Checkbox
        selected={Boolean(value.preferred)}
        onChange={next => onChange('preferred', next)}
        disabled={disabled}
      >
        Preferred supplier option
      </Checkbox>
    </div>
  );
}
