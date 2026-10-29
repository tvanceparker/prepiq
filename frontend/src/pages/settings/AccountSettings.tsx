import { useState } from 'react';
import { useAccountSettings } from './hooks/useAccountSettings';
import AccountDialog from './components/BasicAccountSettingsModal';
import { Workspace, WorkspaceHeader, Panel, workspaceStyles as s } from '../../ui/workspace';
import { Button, Notice } from '../../ui/controls';
export type AccountEdit = 'preferences' | 'email' | 'phone' | 'password';
export default function AccountSettings() {
  const h = useAccountSettings();
  const [edit, setEdit] = useState<AccountEdit | null>(null);
  const [success, setSuccess] = useState('');
  const info = h.accountInfo;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Account Settings"
        eyebrow="Settings"
        description="Your contact details, security and display preferences."
      />
      {h.loadingAccountInfo && <Notice>Loading account…</Notice>}
      {h.errorAccountInfo && (
        <Notice tone="error">
          Unable to load your account. <Button onPress={() => void h.retry()}>Retry</Button>
        </Notice>
      )}
      {success && <Notice tone="success">{success}</Notice>}
      {info && (
        <div className={s.grid}>
          <Panel title="Your account">
            <dl className={s.details}>
              {[
                ['Name', info.name],
                ['Role', info.role],
                ['Restaurant', info.restaurant_name],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value || 'Not provided'}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel title="Contact">
            <dl className={s.details}>
              <div>
                <dt>Email</dt>
                <dd>{info.email}</dd>
              </div>
              <div>
                <dt>Phone</dt>
                <dd>{info.phone || 'Not provided'}</dd>
              </div>
            </dl>
            <div className={s.actions}>
              <Button onPress={() => setEdit('email')}>Change email</Button>
              <Button onPress={() => setEdit('phone')}>Change phone</Button>
            </div>
          </Panel>
          <Panel title="Preferences">
            <dl className={s.details}>
              <div>
                <dt>Appearance</dt>
                <dd>{info.preferences?.theme || 'Dark'}</dd>
              </div>
              <div>
                <dt>Auto logout</dt>
                <dd>
                  {info.preferences?.auto_logout_minutes === 0
                    ? 'Never'
                    : `${info.preferences?.auto_logout_minutes ?? 30} minutes`}
                </dd>
              </div>
            </dl>
            <Button onPress={() => setEdit('preferences')}>Edit preferences</Button>
          </Panel>
          <Panel title="Security">
            <p>Use your current password to authorize account changes.</p>
            <Button onPress={() => setEdit('password')}>Change password</Button>
          </Panel>
        </div>
      )}
      {edit && info && (
        <AccountDialog
          key={edit}
          type={edit}
          account={info}
          actions={h}
          onClose={() => setEdit(null)}
          onSaved={() => {
            setSuccess('Account updated.');
            setEdit(null);
          }}
        />
      )}
    </Workspace>
  );
}
