import { useState } from 'react';
import { useIntegrationSettings } from './hooks/useIntegrationSettings';
import { Workspace, WorkspaceHeader, Panel, Stat, workspaceStyles as s } from '../../ui/workspace';
import { Badge, Button, ModalDialog, Notice, SelectField, Toast } from '../../ui/controls';
import { getErrorMessage } from '../../utils/errors';
export default function IntegrationSettings() {
  const h = useIntegrationSettings();
  const [confirm, setConfirm] = useState(false);
  const external = h.posSettings?.pos_mode === 'external';
  const summary = h.lastSyncResult;
  return (
    <Workspace>
      <WorkspaceHeader
        title="POS integration"
        eyebrow="Settings"
        description="Connect sales data and review synchronization results."
      />
      {h.isLoading && <Notice>Loading integration settings…</Notice>}
      {h.posError && (
        <Notice tone="error">
          {getErrorMessage(h.posError)}{' '}
          <Button onPress={() => void h.refetchSettings()}>Retry</Button>
        </Notice>
      )}
      {h.posSettings && (
        <Panel title="Sales source">
          {external ? (
            <div className={s.stack}>
              <SelectField
                label="POS provider"
                value={h.posSettings.pos_provider || 'square'}
                options={[
                  { id: 'square', label: 'Square' },
                  { id: 'toast', label: 'Toast — coming soon', disabled: true },
                  { id: 'clover', label: 'Clover — coming soon', disabled: true },
                ]}
                onChange={value => {
                  if (value === 'square') h.handleProviderChange(value);
                }}
                disabled={h.isUpdatingMode}
              />
              {h.isStatusLoading && <Notice>Checking connection…</Notice>}
              {h.statusError && (
                <Notice tone="error">
                  Unable to check connection status.{' '}
                  <Button onPress={() => void h.refetchStatus()}>Retry</Button>
                </Notice>
              )}
              {h.posStatus && (
                <>
                  <div className={s.row}>
                    <Badge tone={h.posStatus.connected ? 'success' : 'warning'}>
                      {h.posStatus.connected ? 'Connected' : 'Not connected'}
                    </Badge>
                    <span>{h.posStatus.provider || h.posSettings.pos_provider}</span>
                  </div>
                  <dl className={s.details}>
                    <div>
                      <dt>Merchant</dt>
                      <dd>{h.posStatus.merchant_id || 'Not connected'}</dd>
                    </div>
                    <div>
                      <dt>Last sync</dt>
                      <dd>{h.posStatus.last_sync || 'No sync recorded'}</dd>
                    </div>
                  </dl>
                </>
              )}
              <div className={s.actions}>
                {h.posStatus?.connected ? (
                  <>
                    <Button variant="primary" pending={h.isSyncing} onPress={h.handleSync}>
                      Sync last 7 days
                    </Button>
                    <Button
                      variant="danger"
                      isDisabled={h.isDisconnecting || h.isSyncing}
                      onPress={() => setConfirm(true)}
                    >
                      Disconnect POS
                    </Button>
                  </>
                ) : (
                  <Button
                    variant="primary"
                    pending={h.isConnecting}
                    onPress={() => void h.handleConnectPOS(h.posSettings?.pos_provider || 'square')}
                  >
                    Connect POS
                  </Button>
                )}
                <Button onPress={() => void h.refetchStatus()} isDisabled={h.isStatusLoading}>
                  Refresh status
                </Button>
              </div>
            </div>
          ) : (
            <div className={s.stack}>
              <p>Upload sales manually, or connect a supported POS to import orders.</p>
              <Button pending={h.isUpdatingMode} onPress={() => h.handleModeChange('external')}>
                Set up external POS
              </Button>
            </div>
          )}
        </Panel>
      )}
      {summary && (
        <Panel
          title="Latest sync"
          description={`${summary.start_date} through ${summary.end_date}`}
        >
          <Notice
            tone={
              summary.status === 'failed'
                ? 'error'
                : summary.status === 'partial'
                  ? 'warning'
                  : 'success'
            }
          >
            {summary.message}
          </Notice>
          <div className={s.stats}>
            {[
              ['Orders fetched', summary.total_orders_fetched],
              ['Orders ingested', summary.total_orders_ingested],
              ['Failed orders', summary.total_orders_failed],
              ['Duplicates skipped', summary.duplicate_orders],
            ].map(([label, value]) => (
              <Stat key={label} label={String(label)} value={value} />
            ))}
          </div>
          {!!summary.failed_orders?.length && (
            <>
              <h3>Failed orders</h3>
              <ul>
                {summary.failed_orders.map((row, i) => (
                  <li key={i}>
                    {row.external_id || 'Order'}: {row.reason}
                  </li>
                ))}
              </ul>
            </>
          )}
          {!!summary.unmapped_items?.length && (
            <>
              <h3>Items needing a mapping</h3>
              <ul>
                {summary.unmapped_items.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </>
          )}
          {!!summary.deduction_failures?.length && (
            <>
              <h3>Inventory adjustments needing attention</h3>
              <ul>
                {summary.deduction_failures.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </>
          )}
        </Panel>
      )}
      <ModalDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title="Disconnect POS"
        pending={h.isDisconnecting}
        actions={
          <>
            <Button isDisabled={h.isDisconnecting} onPress={() => setConfirm(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              pending={h.isDisconnecting}
              onPress={() => {
                h.handleDisconnect();
                setConfirm(false);
              }}
            >
              Disconnect
            </Button>
          </>
        }
      >
        <p>Stop importing sales from this POS? Previously imported sales remain available.</p>
      </ModalDialog>
      {h.snackbar.open && (
        <Toast message={h.snackbar.message} tone={h.snackbar.severity} onClose={h.closeSnackbar} />
      )}
    </Workspace>
  );
}
