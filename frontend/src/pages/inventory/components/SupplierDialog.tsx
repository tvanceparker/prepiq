import {
  Button,
  Checkbox,
  Field,
  ModalDialog,
  Notice,
  SelectField,
  TextareaField,
} from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
export default function SupplierDialog({
  open,
  onClose,
  supplier,
  setSupplier,
  onSave,
  pending = false,
  error = null,
}) {
  const change = (key: string, value: any) =>
    setSupplier((current: any) => ({ ...current, [key]: value }));
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title={supplier?.supplier_id ? 'Edit Supplier' : 'Add Supplier'}
      wide
      pending={pending}
      actions={
        <>
          <Button onPress={onClose} isDisabled={pending}>
            Cancel
          </Button>
          <Button variant="primary" pending={pending} onPress={onSave}>
            Save Supplier
          </Button>
        </>
      }
    >
      <div className={s.stack}>
        {error && <Notice tone="error">{error}</Notice>}
        <div className={s.formGrid}>
          {[
            ['name', 'Name'],
            ['type', 'Type'],
            ['region', 'Region'],
            ['contact_info', 'Contact info'],
            ['website', 'Website'],
          ].map(([key, label]) => (
            <Field
              key={key}
              label={label}
              value={supplier?.[key] || ''}
              onChange={event => change(key, event.target.value)}
              disabled={pending}
            />
          ))}
          <Field
            label="Rating"
            type="number"
            min="0"
            max="5"
            step="0.01"
            value={supplier?.rating ?? ''}
            onChange={event => change('rating', event.target.value)}
            disabled={pending}
          />
          <SelectField
            label="Contract Status"
            value={supplier?.contract_status || 'unset'}
            onChange={value => change('contract_status', value === 'unset' ? null : value)}
            disabled={pending}
            options={[
              { id: 'unset', label: 'Unset' },
              ...['Active', 'Expired', 'Pending', 'Terminated'].map(id => ({ id, label: id })),
            ]}
          />
          <Field
            label="Contract Start Date"
            type="date"
            value={supplier?.contract_start_date || ''}
            onChange={event => change('contract_start_date', event.target.value)}
            disabled={pending}
          />
          <Field
            label="Contract End Date"
            type="date"
            value={supplier?.contract_end_date || ''}
            onChange={event => change('contract_end_date', event.target.value)}
            disabled={pending}
          />
        </div>
        <Checkbox
          selected={supplier?.is_active ?? true}
          onChange={value => change('is_active', value)}
          disabled={pending}
        >
          Supplier is active
        </Checkbox>
        <TextareaField
          label="Supplier Feedback"
          rows={4}
          value={supplier?.supplier_feedback || ''}
          onChange={event => change('supplier_feedback', event.target.value)}
          disabled={pending}
        />
      </div>
    </ModalDialog>
  );
}
