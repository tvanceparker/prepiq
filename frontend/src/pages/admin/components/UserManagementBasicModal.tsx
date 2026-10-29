import { useState, type FormEvent } from 'react';
import type { Employee, EmployeeWrite, Role } from '../../../interfaces/admin';
import { Button, Checkbox, Field, ModalDialog, Notice, SelectField } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import { getErrorMessage } from '../../../utils/errors';
export default function EmployeeDialog({
  employee,
  roles,
  onSave,
  onClose,
}: {
  employee: Employee | null;
  roles: Role[];
  onSave: (data: EmployeeWrite) => Promise<void>;
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    name: employee?.name || '',
    email: employee?.email || '',
    username: employee?.username || '',
    phone: employee?.phone || '',
    role_id: employee?.role_id == null ? '' : String(employee.role_id),
    pay_rate: String(employee?.pay_rate ?? ''),
    employment_type: employee?.employment_type || 'hourly',
    password: '',
    is_active: employee?.is_active ?? true,
  });
  const [busy, setBusy] = useState(false),
    [error, setError] = useState('');
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    if (!form.role_id) {
      setError('Choose a role.');
      return;
    }
    setBusy(true);
    try {
      const { password, ...fields } = form;
      await onSave({
        ...fields,
        name: form.name.trim(),
        username: form.username.trim(),
        email: form.email.trim(),
        phone: form.phone || null,
        role_id: Number(form.role_id),
        pay_rate: form.pay_rate === '' ? null : Number(form.pay_rate),
        ...(password ? { password } : {}),
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <ModalDialog
      open
      onClose={onClose}
      title={employee ? 'Edit employee' : 'Add employee'}
      pending={busy}
      actions={
        <>
          <Button isDisabled={busy} onPress={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="employee-form" pending={busy}>
            Save employee
          </Button>
        </>
      }
    >
      <form id="employee-form" className={s.stack} onSubmit={event => void submit(event)}>
        <div className={s.formGrid}>
          {(['name', 'username', 'email', 'phone'] as const).map(key => (
            <Field
              key={key}
              label={{ name: 'Name', username: 'Username', email: 'Email', phone: 'Phone' }[key]}
              required={key !== 'phone'}
              type={key === 'email' ? 'email' : key === 'phone' ? 'tel' : 'text'}
              value={form[key]}
              disabled={busy}
              onChange={e => setForm({ ...form, [key]: e.target.value })}
            />
          ))}
          <Field
            label="Pay rate"
            type="number"
            min={0}
            step="0.01"
            value={form.pay_rate}
            onChange={e => setForm({ ...form, pay_rate: e.target.value })}
            disabled={busy}
          />
          <SelectField
            label="Employment type"
            value={form.employment_type}
            options={[
              { id: 'hourly', label: 'Hourly' },
              { id: 'salary', label: 'Salary' },
            ]}
            onChange={value => setForm({ ...form, employment_type: value || 'hourly' })}
            disabled={busy}
          />
          <SelectField
            label="Role"
            value={form.role_id}
            options={roles.map(role => ({ id: String(role.role_id), label: role.name }))}
            onChange={value => setForm({ ...form, role_id: value || '' })}
            disabled={busy}
          />
          <Field
            label={employee ? 'New password (leave blank to keep)' : 'Password'}
            type="password"
            autoComplete="new-password"
            required={!employee}
            value={form.password}
            onChange={e => setForm({ ...form, password: e.target.value })}
            disabled={busy}
          />
        </div>
        {employee && (
          <Checkbox
            selected={form.is_active}
            onChange={is_active => setForm({ ...form, is_active })}
            disabled={busy}
          >
            Active account
          </Checkbox>
        )}
        {error && <Notice tone="error">{error}</Notice>}
      </form>
    </ModalDialog>
  );
}
