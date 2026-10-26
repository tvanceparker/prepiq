import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  Field,
  ModalDialog,
  Notice,
  SelectField,
  TextareaField,
} from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import type { InventoryDeductionDiscrepancy, LotBreakdown } from '../../../interfaces/inventory';

type LotAdjustDialogMode = 'lot-adjust' | 'review';

interface LotAdjustDialogProps {
  open: boolean;
  onClose: () => void;
  mode?: LotAdjustDialogMode;
  inventoryId: number;
  inventoryName: string;
  unit: string;
  inventoryQuantity: number;
  lots: LotBreakdown[];
  defaultLotId?: number | null;
  reviewDiscrepancy?: InventoryDeductionDiscrepancy | null;
  loading?: boolean;
  onSubmitAdjustment: (payload: {
    inventory_id: number;
    lot_id: number;
    adjustment_quantity: number;
    usage_type: string;
    notes?: string;
  }) => Promise<void>;
  onSubmitCount: (payload: {
    inventory_id: number;
    counted_quantity: number;
    lot_id?: number | null;
    reason?: string | null;
    notes?: string;
  }) => Promise<void>;
}

const usageOptions = [
  { value: 'manual_addition', label: 'Add to inventory' },
  { value: 'manual_adjustment', label: 'Subtract (adjustment)' },
  { value: 'waste', label: 'Waste' },
  { value: 'spoilage', label: 'Spoilage' },
];

const reviewReasonOptions = [
  { value: 'count_correction', label: 'Count correction' },
  { value: 'waste_not_logged', label: 'Waste not logged' },
  { value: 'receipt_not_entered', label: 'Receipt not entered' },
  { value: 'prep_variance', label: 'Prep variance' },
  { value: 'other', label: 'Other' },
];

export const LotAdjustDialog: React.FC<LotAdjustDialogProps> = ({
  open,
  onClose,
  mode = 'lot-adjust',
  inventoryId,
  inventoryName,
  unit,
  inventoryQuantity,
  lots,
  defaultLotId,
  reviewDiscrepancy,
  loading = false,
  onSubmitAdjustment,
  onSubmitCount,
}) => {
  const [lotId, setLotId] = useState<number | null>(defaultLotId ?? null);
  const [usageType, setUsageType] = useState<string>('manual_adjustment');
  const [quantity, setQuantity] = useState<string>('');
  const [countedQuantity, setCountedQuantity] = useState<string>('');
  const [reason, setReason] = useState<string>('count_correction');
  const [notes, setNotes] = useState<string>('');
  const [error, setError] = useState<string | null>(null);

  const initialized = useRef(false);
  useEffect(() => {
    if (!open) initialized.current = false;
    if (open && !initialized.current) {
      initialized.current = true;
      setLotId(defaultLotId ?? (lots.length > 0 ? lots[0].lot_id : null));
      setQuantity('');
      setCountedQuantity('');
      setUsageType('manual_adjustment');
      setReason('count_correction');
      setNotes('');
      setError(null);
    }
  }, [open, defaultLotId, lots]);

  const selectedLot = useMemo(() => lots.find(l => l.lot_id === lotId) || null, [lots, lotId]);
  const isSubtract = usageType !== 'manual_addition';

  const handleSubmit = async () => {
    try {
      if (mode === 'review') {
        const nextCount = Number(countedQuantity);
        if (!countedQuantity.trim() || !Number.isFinite(nextCount) || nextCount < 0) {
          setError('Current counted stock must be zero or greater.');
          return;
        }

        await onSubmitCount({
          inventory_id: inventoryId,
          counted_quantity: nextCount,
          lot_id: defaultLotId ?? undefined,
          reason,
          notes: notes.trim() || undefined,
        });
      } else {
        if (!lotId) {
          setError('Select a lot to adjust.');
          return;
        }

        const qty = Number(quantity);
        if (!Number.isFinite(qty) || qty <= 0) {
          setError('Quantity must be greater than zero.');
          return;
        }

        if (isSubtract && selectedLot && qty > selectedLot.remaining_quantity) {
          setError('Cannot subtract more than the selected lot has remaining.');
          return;
        }

        await onSubmitAdjustment({
          inventory_id: inventoryId,
          lot_id: lotId,
          adjustment_quantity: qty,
          usage_type: usageType,
          notes: notes.trim() || undefined,
        });
      }

      onClose();
    } catch (err: any) {
      setError(err?.message || 'Failed to update inventory.');
    }
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title={mode === 'review' ? 'Set current stock' : `Adjust stock for ${inventoryName}`}
      pending={loading}
      actions={
        <>
          <Button onPress={onClose} isDisabled={loading}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onPress={handleSubmit}
            pending={loading}
            isDisabled={mode === 'lot-adjust' && !lots.length}
          >
            {loading ? 'Saving…' : mode === 'review' ? 'Set current stock' : 'Submit adjustment'}
          </Button>
        </>
      }
    >
      <div className={s.stack}>
        <p className={s.muted}>
          {mode === 'review'
            ? 'Count what is physically on hand now. The system compares the count with inventory and records the difference.'
            : 'Adjust the selected lot only. Choose the correct lot before recording a movement.'}
        </p>
        {reviewDiscrepancy && mode === 'review' && (
          <Notice tone="warning">
            Inventory: {reviewDiscrepancy.current_quantity_on_hand} {unit}. Required for the failed
            deduction: {reviewDiscrepancy.required_quantity} {unit}. Shortfall:{' '}
            {reviewDiscrepancy.shortfall_quantity} {unit}.
          </Notice>
        )}
        {mode === 'review' ? (
          <>
            <Field
              label={`Current counted stock (${unit})`}
              type="number"
              min="0"
              step="any"
              value={countedQuantity}
              onChange={event => setCountedQuantity(event.target.value)}
              required
            />
            <SelectField
              label="Reason"
              value={reason}
              onChange={setReason}
              options={reviewReasonOptions.map(option => ({
                id: option.value,
                label: option.label,
              }))}
            />
          </>
        ) : (
          <>
            <SelectField
              label="Lot"
              value={lotId == null ? null : String(lotId)}
              onChange={value => setLotId(Number(value))}
              options={lots.map(lot => ({
                id: String(lot.lot_id),
                label: `Lot #${lot.lot_id} — ${lot.remaining_quantity} ${unit} remaining`,
              }))}
            />
            <Field
              label={`Quantity (${unit})`}
              type="number"
              min="0"
              step="any"
              value={quantity}
              onChange={event => setQuantity(event.target.value)}
              required
            />
            <SelectField
              label="Usage type"
              value={usageType}
              onChange={setUsageType}
              options={usageOptions.map(option => ({ id: option.value, label: option.label }))}
            />
          </>
        )}
        <TextareaField
          label="Notes (optional)"
          value={notes}
          onChange={event => setNotes(event.target.value)}
        />
        <p className={s.muted}>
          Quantity on hand in inventory: {inventoryQuantity} {unit}
        </p>
        {mode === 'lot-adjust' && selectedLot && (
          <p className={s.muted}>
            Lot #{selectedLot.lot_id} remaining: {selectedLot.remaining_quantity} {unit}
          </p>
        )}
        {error && <Notice tone="error">{error}</Notice>}
      </div>
    </ModalDialog>
  );
};
export default LotAdjustDialog;
