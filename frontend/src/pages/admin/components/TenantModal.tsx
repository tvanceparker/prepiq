import { useState, type FormEvent } from 'react';
import * as Yup from 'yup';
import type {
  DayHours,
  TenantInfoUpdateRequest,
  TenantModalProps,
} from '../../../interfaces/admin';
import { formatPhoneNumber } from '../../../forms/tenantFormHelpers';
import { tenantInfoSchema } from '../../../schemas/tenantSchema';
import { Button, Checkbox, Field, ModalDialog, Notice } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import { getErrorMessage } from '../../../utils/errors';
const weekdays: DayHours['day'][] = [
  'Monday',
  'Tuesday',
  'Wednesday',
  'Thursday',
  'Friday',
  'Saturday',
  'Sunday',
];
export default function TenantModal({ visible, initialData, onSave, onClose }: TenantModalProps) {
  const [form, setForm] = useState<TenantInfoUpdateRequest>(() => ({
    ...initialData,
    hours_of_operation: weekdays.map(
      day =>
        initialData.hours_of_operation.find(row => row.day === day) || {
          day,
          is_closed: true,
          open_time: '',
          close_time: '',
        }
    ),
  }));
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState('');
  const updateHour = (index: number, patch: Partial<DayHours>) =>
    setForm(prev => ({
      ...prev,
      hours_of_operation: prev.hours_of_operation.map((row, i) =>
        i === index ? { ...row, ...patch } : row
      ),
    }));
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setFailure('');
    setErrors({});
    try {
      await tenantInfoSchema.validate(form, { abortEarly: false });
    } catch (err) {
      if (err instanceof Yup.ValidationError)
        setErrors(Object.fromEntries(err.inner.filter(e => e.path).map(e => [e.path!, e.message])));
      return;
    }
    setSaving(true);
    try {
      await onSave({ ...form, name: form.name.trim(), email: form.email.trim() });
      onClose();
    } catch (err) {
      setFailure(getErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };
  return (
    <ModalDialog
      open={visible}
      onClose={onClose}
      title="Edit restaurant"
      pending={saving}
      wide
      actions={
        <>
          <Button isDisabled={saving} onPress={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="tenant-form" pending={saving}>
            Save restaurant
          </Button>
        </>
      }
    >
      <form id="tenant-form" onSubmit={event => void submit(event)} className={s.stack}>
        <div className={s.formGrid}>
          {(['name', 'email', 'phone', 'address', 'city', 'state', 'zip_code'] as const).map(
            key => (
              <Field
                key={key}
                label={
                  {
                    name: 'Restaurant name',
                    email: 'Email',
                    phone: 'Phone',
                    address: 'Address',
                    city: 'City',
                    state: 'State',
                    zip_code: 'ZIP code',
                  }[key]
                }
                type={key === 'email' ? 'email' : 'text'}
                required={key === 'name' || key === 'email'}
                value={form[key] || ''}
                error={errors[key]}
                onChange={e =>
                  setForm({
                    ...form,
                    [key]: key === 'phone' ? formatPhoneNumber(e.target.value) : e.target.value,
                  })
                }
                disabled={saving}
              />
            )
          )}
        </div>
        <h3>Service hours</h3>
        {form.hours_of_operation.map((day, index) => (
          <fieldset key={day.day} className={s.stack}>
            <legend>{day.day}</legend>
            <Checkbox
              selected={day.is_closed}
              onChange={value => updateHour(index, { is_closed: value })}
              disabled={saving}
            >
              Closed
            </Checkbox>
            {!day.is_closed && (
              <div className={s.formGrid}>
                <Field
                  label={`${day.day} opening time`}
                  type="time"
                  value={day.open_time || ''}
                  error={errors[`hours_of_operation[${index}].open_time`]}
                  required
                  disabled={saving}
                  onChange={e => updateHour(index, { open_time: e.target.value })}
                />
                <Field
                  label={`${day.day} closing time`}
                  type="time"
                  value={day.close_time || ''}
                  error={errors[`hours_of_operation[${index}].close_time`]}
                  required
                  disabled={saving}
                  onChange={e => updateHour(index, { close_time: e.target.value })}
                />
              </div>
            )}
          </fieldset>
        ))}
        {failure && <Notice tone="error">{failure}</Notice>}
      </form>
    </ModalDialog>
  );
}
