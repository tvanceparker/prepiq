import { useState } from 'react';
import useTenantInfo from './hooks/useTenantInfo';
import TenantModal from './components/TenantModal';
import type { TenantInfoUpdateRequest } from '../../interfaces/admin';
import { Workspace, WorkspaceHeader, Panel, workspaceStyles as s } from '../../ui/workspace';
import { Badge, Button, Notice } from '../../ui/controls';
export default function TenantInfo() {
  const { info, loading, error, retry, saveTenantInfo } = useTenantInfo();
  const [draft, setDraft] = useState<TenantInfoUpdateRequest | null>(null);
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Administration"
        title="Restaurant profile"
        description="Contact details, service hours and subscription."
        actions={
          info && (
            <Button
              onPress={() =>
                setDraft({
                  name: info.name,
                  email: info.email,
                  phone: info.phone || '',
                  address: info.address || '',
                  city: info.city || '',
                  state: info.state || '',
                  zip_code: info.zip_code || '',
                  hours_of_operation: info.hours_of_operation,
                })
              }
            >
              Edit restaurant
            </Button>
          )
        }
      />
      {loading && <Notice>Loading restaurant profile…</Notice>}
      {error && (
        <Notice tone="error">
          Unable to load the restaurant profile. <Button onPress={() => void retry()}>Retry</Button>
        </Notice>
      )}
      {info && (
        <>
          <div className={s.grid}>
            <Panel title={info.name}>
              <dl className={s.details}>
                {[
                  ['Email', info.email],
                  ['Phone', info.phone],
                  [
                    'Address',
                    [info.address, info.city, info.state, info.zip_code].filter(Boolean).join(', '),
                  ],
                ].map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{value || 'Not provided'}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
            <Panel title="Subscription">
              <dl className={s.details}>
                <div>
                  <dt>Plan</dt>
                  <dd>{info.subscription_tier}</dd>
                </div>
                <div>
                  <dt>Status</dt>
                  <dd>
                    <Badge tone={info.subscription_status === 'active' ? 'success' : 'warning'}>
                      {info.subscription_status}
                    </Badge>
                  </dd>
                </div>
                <div>
                  <dt>Expires</dt>
                  <dd>{info.expiry_date?.slice(0, 10) || 'No expiry recorded'}</dd>
                </div>
              </dl>
            </Panel>
          </div>
          <Panel title="Service hours">
            <dl className={s.details}>
              {info.hours_of_operation.map(day => (
                <div key={day.day}>
                  <dt>{day.day}</dt>
                  <dd>
                    {day.is_closed
                      ? 'Closed'
                      : `${day.open_time || 'Not set'} – ${day.close_time || 'Not set'}`}
                  </dd>
                </div>
              ))}
            </dl>
          </Panel>
        </>
      )}
      {draft && (
        <TenantModal
          visible
          initialData={draft}
          onClose={() => setDraft(null)}
          onSave={async data => {
            await saveTenantInfo(data);
          }}
        />
      )}
    </Workspace>
  );
}
