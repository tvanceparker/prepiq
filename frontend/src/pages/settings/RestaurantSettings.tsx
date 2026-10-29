import { useContext, useState } from 'react';
import { AuthContext } from '../../contexts/AuthContext';
import { useRestaurantSettings } from './hooks/useRestaurantSettings';
import RestaurantDialog from './components/BasicRestaurantSettingsModal';
import ManualEodRunCard from './components/ManualEodRunCard';
import type { RestaurantSettings as Settings } from '../../interfaces/settings';
import { Workspace, WorkspaceHeader, Panel, workspaceStyles as s } from '../../ui/workspace';
import { Badge, Button, Notice } from '../../ui/controls';
export default function RestaurantSettings() {
  const { tier } = useContext(AuthContext);
  const h = useRestaurantSettings();
  const [draft, setDraft] = useState<Settings | null>(null);
  const data = h.settings;
  return (
    <Workspace>
      <WorkspaceHeader
        title="Restaurant Settings"
        eyebrow="Settings"
        description="Forecasting, sales channels and daily operations."
        actions={
          data && (
            <Button
              onPress={() =>
                setDraft({
                  ...data,
                  inventory_deduction_mode: data.inventory_deduction_mode || 'eod',
                })
              }
            >
              Edit settings
            </Button>
          )
        }
      />
      {h.loading && <Notice>Loading settings…</Notice>}
      {h.error && (
        <Notice tone="error">
          Unable to load restaurant settings. <Button onPress={() => void h.retry()}>Retry</Button>
        </Notice>
      )}
      {data && (
        <>
          <Panel title="Operations">
            <dl className={s.details}>
              {[
                ['Forecast horizon', `${data.forecast_length} days`],
                ['Timezone', data.timezone || 'Not configured'],
                ['EOD on closed days', data.eod_run_when_closed ? 'Enabled' : 'Disabled'],
                ['EOD after closing', `${data.eod_run_after_close_mins} minutes`],
                [
                  'Inventory deduction',
                  data.inventory_deduction_mode === 'real_time' ? 'Real time' : 'End of day',
                ],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </Panel>
          <Panel title="Sales channels">
            <div className={s.actions}>
              {data.sales_channels?.length ? (
                data.sales_channels.map(channel => <Badge key={channel}>{channel}</Badge>)
              ) : (
                <p>No sales channels configured.</p>
              )}
            </div>
          </Panel>
          <ManualEodRunCard />
        </>
      )}
      {draft && (
        <RestaurantDialog
          initial={draft}
          full={tier === 'full'}
          onSave={h.saveSettings}
          onClose={() => setDraft(null)}
        />
      )}
    </Workspace>
  );
}
