import { Button, ModalDialog, Notice } from '../../../ui/controls';
import { EmptyState, Workspace, workspaceStyles as s } from '../../../ui/workspace';
import { useLotInfo, useUsedUsageLogs, useWastedUsageLogs } from '../hooks/useInventoryTable';

export default function ChipInfoPopper({
  lotId,
  type,
  open,
  onClose,
}: {
  lotId: number | null;
  type: 'added' | 'used' | 'wasted' | null;
  open: boolean;
  onClose: () => void;
}) {
  const info = useLotInfo(open && type === 'added' ? lotId : null);
  const used = useUsedUsageLogs(open && type === 'used' ? lotId : null);
  const wasted = useWastedUsageLogs(open && type === 'wasted' ? lotId : null);
  const loading = type === 'added' ? info.loading : type === 'used' ? used.loading : wasted.loading;
  const error = type === 'added' ? info.error : type === 'used' ? used.error : wasted.error;
  const logs = type === 'used' ? used.usedLogs : wasted.wastedLogs;
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title={type === 'added' ? 'Supplier info' : type === 'used' ? 'Used logs' : 'Waste logs'}
      actions={<Button onPress={onClose}>Close</Button>}
    >
      <Workspace>
        {loading ? (
          <p role="status">Loading lot history…</p>
        ) : error ? (
          <Notice tone="error">
            Lot history could not be loaded. Close and reopen this history to retry.
          </Notice>
        ) : type === 'added' ? (
          info.lotInfo ? (
            <div className={s.stack}>
              <p>
                <strong>Supplier:</strong> {info.lotInfo.supplier?.supplier_name || 'Unavailable'}
              </p>
              <p>
                <strong>Packs:</strong> {info.lotInfo.supplier?.pack_description || 'Unavailable'}
              </p>
              <p>
                <strong>Cost/unit:</strong> {info.lotInfo.supplier?.cost_per_unit ?? 'Unavailable'}
              </p>
              <p>
                <strong>Status:</strong> {info.lotInfo.status}
              </p>
              <p>
                <strong>Spoilage expected:</strong>{' '}
                {info.lotInfo.spoilage_expected_date || 'Unavailable'}
              </p>
            </div>
          ) : (
            <EmptyState title="No supplier information" />
          )
        ) : logs.length ? (
          <ul className={s.list}>
            {logs.map(log => (
              <li key={log.usage_id}>
                <div className={s.stack}>
                  <p>
                    <strong>
                      {log.used_quantity} {log.unit}
                    </strong>{' '}
                    · {log.used_date}
                  </p>
                  <p className={s.muted}>{log.usage_type}</p>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No usage logs" />
        )}
      </Workspace>
    </ModalDialog>
  );
}
