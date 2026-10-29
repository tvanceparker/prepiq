import { useState, type FormEvent } from 'react';
import type { AccountEdit } from '../AccountSettings';
import type { AccountInfo } from '../../../interfaces/settings';
import type { Preferences } from '../../../interfaces/auth';
import type { useAccountSettings } from '../hooks/useAccountSettings';
import { Button, Checkbox, Field, ModalDialog, Notice, SelectField } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import { getErrorMessage } from '../../../utils/errors';
export default function AccountDialog({
  type,
  account,
  actions,
  onClose,
  onSaved,
}: {
  type: AccountEdit;
  account: AccountInfo;
  actions: ReturnType<typeof useAccountSettings>;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [currentPassword, setCurrent] = useState(''),
    [value, setValue] = useState(
      type === 'email' ? account.email : type === 'phone' ? account.phone || '' : ''
    );
  const [confirm, setConfirm] = useState('');
  const [prefs, setPrefs] = useState<Preferences>({
    theme: ['light', 'dark', 'system'].includes(account.preferences?.theme)
      ? account.preferences!.theme
      : 'dark',
    auto_logout_minutes: account.preferences?.auto_logout_minutes ?? 30,
  });
  const [error, setError] = useState('');
  const busy = actions.updateLoading;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');
    if (type === 'password' && value !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    try {
      if (type === 'preferences') await actions.savePreferences(prefs);
      else if (type === 'email')
        await actions.updateUserEmail({ currentPassword, newEmail: value });
      else if (type === 'phone')
        await actions.updateUserPhone({ currentPassword, newPhone: value });
      else await actions.changeUserPassword({ currentPassword, newPassword: value });
      onSaved();
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };
  const title = {
    preferences: 'Edit preferences',
    email: 'Change email',
    phone: 'Change phone',
    password: 'Change password',
  }[type];
  return (
    <ModalDialog
      open
      onClose={onClose}
      title={title}
      pending={busy}
      actions={
        <>
          <Button onPress={onClose} isDisabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="account-form" pending={busy}>
            Save changes
          </Button>
        </>
      }
    >
      <form id="account-form" className={s.stack} onSubmit={event => void submit(event)}>
        {type === 'preferences' ? (
          <>
            <SelectField
              label="Appearance"
              value={prefs.theme}
              options={[
                { id: 'dark', label: 'Dark' },
                { id: 'light', label: 'Light' },
                { id: 'system', label: 'System' },
              ]}
              onChange={theme => setPrefs({ ...prefs, theme: theme as Preferences['theme'] })}
              disabled={busy}
            />
            <Checkbox
              selected={prefs.auto_logout_minutes === 0}
              onChange={never => setPrefs({ ...prefs, auto_logout_minutes: never ? 0 : 30 })}
              disabled={busy}
            >
              Never automatically log out
            </Checkbox>
            {prefs.auto_logout_minutes !== 0 && (
              <Field
                label="Auto logout after minutes"
                type="number"
                min={1}
                max={120}
                step={1}
                required
                value={prefs.auto_logout_minutes}
                onChange={e => setPrefs({ ...prefs, auto_logout_minutes: Number(e.target.value) })}
                disabled={busy}
              />
            )}
          </>
        ) : (
          <>
            <Field
              label="Current password"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={e => setCurrent(e.target.value)}
              disabled={busy}
            />
            <Field
              label={
                type === 'email' ? 'New email' : type === 'phone' ? 'New phone' : 'New password'
              }
              type={type === 'email' ? 'email' : type === 'phone' ? 'tel' : 'password'}
              required={type !== 'phone'}
              autoComplete={type === 'password' ? 'new-password' : undefined}
              value={value}
              onChange={e => setValue(e.target.value)}
              disabled={busy}
            />
            {type === 'password' && (
              <Field
                label="Confirm new password"
                type="password"
                required
                autoComplete="new-password"
                value={confirm}
                onChange={e => setConfirm(e.target.value)}
                disabled={busy}
              />
            )}
          </>
        )}
        {error && <Notice tone="error">{error}</Notice>}
      </form>
    </ModalDialog>
  );
}
