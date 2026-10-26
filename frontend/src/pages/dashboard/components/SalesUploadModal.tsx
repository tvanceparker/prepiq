import { useEffect, useState } from 'react';
import { FileUp } from 'lucide-react';
import { Button, FileField, ModalDialog, Notice } from '../../../ui/controls';
import { DataTable } from '../../../ui/DataTable';
import { Panel, Workspace, workspaceStyles as s } from '../../../ui/workspace';
import type { SalesUploadResponseDTO } from '../../../interfaces/dashboardInterfaceFrontend';

export default function SalesUploadModal({
  isOpen,
  onClose,
  onUpload,
  onReset,
  result,
  uploadError,
  uploading,
}: {
  isOpen: boolean;
  onClose: () => void;
  onUpload: (file: File, overwrite?: boolean) => Promise<SalesUploadResponseDTO>;
  onReset: () => void;
  result: SalesUploadResponseDTO | null;
  uploadError: Error | null;
  uploading: boolean;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [conflict, setConflict] = useState(false);
  const [localError, setLocalError] = useState('');
  useEffect(() => {
    if (!isOpen) {
      setFile(null);
      setConflict(false);
      setLocalError('');
    }
  }, [isOpen]);
  const upload = async (candidate: File, overwrite = false) => {
    if (uploading) return;
    if (!/\.(csv|xlsx)$/i.test(candidate.name)) {
      setLocalError('Choose a CSV or XLSX sales file.');
      return;
    }
    setFile(candidate);
    setLocalError('');
    try {
      await onUpload(candidate, overwrite);
      setFile(null);
      setConflict(false);
    } catch (error) {
      const status = (error as { response?: { status?: number } })?.response?.status;
      if (status === 409 || (error instanceof Error && error.message.includes('409')))
        setConflict(true);
    }
  };
  const reset = () => {
    setFile(null);
    setConflict(false);
    setLocalError('');
    onReset();
  };
  const warnings =
    result &&
    (result.skipped_rows > 0 ||
      result.duplicate_rows > 0 ||
      result.row_errors.length > 0 ||
      result.overwritten_rows > 0);
  return (
    <ModalDialog
      open={isOpen}
      onClose={onClose}
      title="Upload sales data"
      wide
      pending={uploading}
      actions={
        <>
          {(result || uploadError) && (
            <Button onPress={reset} isDisabled={uploading}>
              Upload another file
            </Button>
          )}
          <Button onPress={onClose} isDisabled={uploading}>
            Close
          </Button>
        </>
      }
    >
      <Workspace>
        <Panel
          title="CSV or XLSX"
          description="Use a downloaded sales template, or a file with the columns listed below."
        >
          <div
            className={s.stack}
            onDragOver={event => event.preventDefault()}
            onDrop={event => {
              event.preventDefault();
              if (!uploading && !conflict && event.dataTransfer.files[0])
                void upload(event.dataTransfer.files[0]);
            }}
          >
            <p className={s.muted}>
              <FileUp size={18} aria-hidden="true" /> Drop a file here or choose one below. Upload
              results include row-level validation issues.
            </p>
            <FileField
              label="Sales file"
              accept=".csv,.xlsx"
              disabled={uploading || conflict}
              onChange={event => {
                const next = event.target.files?.[0];
                if (next) void upload(next);
                event.target.value = '';
              }}
            />
            {uploading && <p role="status">Uploading sales data…</p>}
          </div>
        </Panel>
        {conflict && (
          <Notice tone="warning">
            <div className={s.stack}>
              <p>
                Sales data already exists for this date. Overwriting replaces the matching existing
                sales.
              </p>
              <div className={s.actions}>
                <Button
                  variant="danger"
                  pending={uploading}
                  onPress={() => {
                    if (file) void upload(file, true);
                  }}
                >
                  Overwrite existing sales data
                </Button>
                <Button onPress={reset} isDisabled={uploading}>
                  Cancel overwrite
                </Button>
              </div>
            </div>
          </Notice>
        )}
        {(localError || (uploadError && !conflict)) && (
          <Notice tone="error">{localError || uploadError?.message}</Notice>
        )}
        {result && (
          <>
            <Notice tone={warnings ? 'warning' : 'success'} live>
              {result.message}
            </Notice>
            <dl className={s.formGrid}>
              {[
                ['Attempted', result.attempted_rows],
                ['Inserted', result.inserted_rows],
                ['Skipped', result.skipped_rows],
                ['Duplicates', result.duplicate_rows],
                ['Overwritten', result.overwritten_rows],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className={s.muted}>{label}</dt>
                  <dd className={s.statValue}>{value}</dd>
                </div>
              ))}
            </dl>
            <p className={s.muted}>
              Dates: {result.sale_dates.join(', ') || 'None'} · Channels:{' '}
              {result.channels.map(value => value || 'Unspecified').join(', ') || 'None'}
            </p>
            {result.row_errors.length > 0 && (
              <DataTable
                label="Sales upload errors"
                data={result.row_errors}
                columns={[
                  { accessorKey: 'row_number', header: 'Row', size: 100 },
                  { accessorKey: 'code', header: 'Code', size: 180 },
                  { accessorKey: 'message', header: 'Message', size: 300 },
                  {
                    id: 'data',
                    header: 'Row data',
                    accessorFn: row =>
                      Object.entries(row.row_data || {})
                        .map(([key, value]) => `${key}: ${String(value)}`)
                        .join(' | '),
                    size: 320,
                  },
                ]}
              />
            )}
          </>
        )}
        <p className={s.muted}>
          Required file columns: sale_timestamp, menu_item_id, menu_item_name, quantity_sold,
          sales_channel. Skipped rows may include duplicates, blank or zero quantities, and
          validation failures.
        </p>
      </Workspace>
    </ModalDialog>
  );
}
