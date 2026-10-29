import React, { useState } from 'react';
import { DataTable, type ColumnDef } from '../../../ui/DataTable';
import { Badge, Button, Field, ModalDialog, Notice } from '../../../ui/controls';
import styles from '../../sales/Reports.module.css';
const tone = (severity: string) =>
  severity === 'urgent' || severity === 'error'
    ? 'error'
    : severity === 'warning'
      ? 'warning'
      : 'info';
export default function AlertsFeedTableBasic({
  alerts,
  loading,
  isCardView,
  onFixSubmit,
  onReviewInInventory,
  onResolve,
  onAcknowledge,
  isFixable,
}) {
  const [editing, setEditing] = useState<any>(null);
  const [value, setValue] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const openFix = (alert: any) => {
    setEditing(alert);
    setError('');
    setValue(
      alert.alert_type === 'Inventory:DeductionFailed'
        ? ''
        : String(alert.meta?.sales_channel ?? alert.meta?.quantity_sold ?? '')
    );
  };
  const fix = async () => {
    setPending(true);
    setError('');
    try {
      const success = await onFixSubmit(editing, value);
      if (success === false) setError('Could not fix this alert. Check the value and try again.');
      else setEditing(null);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not fix alert.');
    } finally {
      setPending(false);
    }
  };
  const details = (alert: any) => (
    <div className={styles.stack}>
      <strong>{alert.title || alert.alert_type}</strong>
      <p>{alert.message}</p>
      <details className={styles.disclosure}>
        <summary>Details for alert {alert.alert_id}</summary>
        <dl>
          <dt>Created</dt>
          <dd>{alert.created_at ? new Date(alert.created_at).toLocaleString() : 'Unavailable'}</dd>
          <dt>Role / employee</dt>
          <dd>
            {alert.role || 'System'} / {alert.employee_id ?? '—'}
          </dd>
          {Object.entries(alert.meta || {}).map(([key, entry]) => (
            <React.Fragment key={key}>
              <dt>{key.replace(/_/g, ' ')}</dt>
              <dd>{typeof entry === 'object' ? JSON.stringify(entry) : String(entry ?? '—')}</dd>
            </React.Fragment>
          ))}
        </dl>
      </details>
    </div>
  );
  const actions = (alert: any) => (
    <div className={styles.row}>
      {alert.status !== 'resolved' && (
        <>
          <Button
            size="small"
            isDisabled={loading || alert.is_acknowledged}
            onPress={() => onAcknowledge(alert.alert_id)}
          >
            Acknowledge
          </Button>
          <Button size="small" isDisabled={loading} onPress={() => onResolve(alert.alert_id)}>
            Resolve
          </Button>
          {isFixable(alert) && (
            <Button
              size="small"
              variant="primary"
              isDisabled={loading}
              onPress={() => openFix(alert)}
            >
              {alert.alert_type === 'DataQuality:MissingChannel' ? 'Set Channel' : 'Fix Now'}
            </Button>
          )}
        </>
      )}
      {alert.alert_type.startsWith('Inventory:') && (
        <Button size="small" onPress={() => onReviewInInventory?.(alert)}>
          Review In Inventory
        </Button>
      )}
    </div>
  );
  const columns: ColumnDef<any>[] = [
    {
      accessorKey: 'alert_type',
      header: 'Alert',
      size: 400,
      cell: ({ row }) => details(row.original),
    },
    {
      accessorKey: 'severity',
      header: 'Severity',
      cell: ({ getValue }) => (
        <Badge tone={tone(String(getValue()))}>{String(getValue()).toUpperCase()}</Badge>
      ),
    },
    {
      accessorKey: 'status',
      header: 'Status',
    },
    {
      accessorKey: 'created_at',
      header: 'Created',
      cell: ({ getValue }) => (getValue() ? new Date(String(getValue())).toLocaleString() : '—'),
    },
    {
      id: 'actions',
      header: 'Actions',
      size: 350,
      enableSorting: false,
      enableColumnFilter: false,
      cell: ({ row }) => actions(row.original),
    },
  ];
  return (
    <>
      {isCardView ? (
        <div className={styles.cards}>
          {alerts.map(alert => (
            <article key={alert.alert_id} className={styles.panel}>
              <div className={styles.row}>
                <Badge tone={tone(alert.severity)}>{alert.severity.toUpperCase()}</Badge>
                <Badge>{alert.status}</Badge>
              </div>
              {details(alert)}
              {actions(alert)}
            </article>
          ))}
        </div>
      ) : (
        <DataTable
          label="Alert queue"
          data={alerts}
          columns={columns}
          getRowId={alert => String(alert.alert_id)}
        />
      )}
      <ModalDialog
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title="Fix Alert"
        pending={pending}
        actions={
          <>
            <Button onPress={() => setEditing(null)} isDisabled={pending}>
              Cancel
            </Button>
            <Button variant="primary" onPress={fix} pending={pending} isDisabled={!value.trim()}>
              Confirm
            </Button>
          </>
        }
      >
        <div className={styles.form}>
          {error && <Notice tone="error">{error}</Notice>}
          <p>{editing?.message}</p>
          <Field
            label={
              editing?.alert_type === 'Inventory:DeductionFailed'
                ? 'Counted inventory quantity'
                : editing?.alert_type === 'DataQuality:MissingChannel'
                  ? 'Sales Channel'
                  : 'Quantity Sold'
            }
            type={editing?.alert_type === 'DataQuality:MissingChannel' ? 'text' : 'number'}
            min={0}
            value={value}
            onChange={event => setValue(event.target.value)}
            help={
              editing?.alert_type === 'Inventory:DeductionFailed'
                ? 'Enter a physical count in the alert’s unit. This reconciles inventory and its review flags.'
                : undefined
            }
          />
        </div>
      </ModalDialog>
    </>
  );
}
