import type { LotBreakdown } from '../../../interfaces/inventory';
import { Button, ModalDialog } from '../../../ui/controls';
import { EmptyState, Panel, Workspace, workspaceStyles as s } from '../../../ui/workspace';

export default function PackagingPopper({
  open,
  lots,
  batchRecipeId,
  onClose,
  onChipClick,
  onAdjustLot,
}: {
  open: boolean;
  lots: LotBreakdown[];
  batchRecipeId: number | null;
  onClose: () => void;
  onChipClick: (lotId: number, type: 'added' | 'used' | 'wasted') => void;
  onAdjustLot: (lotId: number) => void;
}) {
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title="Packaging breakdown"
      wide
      actions={<Button onPress={onClose}>Close</Button>}
    >
      <Workspace>
        {lots.length ? (
          lots.map(lot => (
            <Panel
              key={lot.lot_id}
              title={`Lot #${lot.lot_id}`}
              description={`${batchRecipeId ? 'Made on' : 'Delivered'}: ${lot.delivery_date}`}
              actions={
                <Button size="small" onPress={() => onAdjustLot(lot.lot_id)}>
                  Adjust this lot
                </Button>
              }
            >
              <div className={s.stack}>
                <div className={s.actions}>
                  <Button size="small" onPress={() => onChipClick(lot.lot_id, 'added')}>
                    Received {lot.quantity} {lot.unit}
                  </Button>
                  <Button size="small" onPress={() => onChipClick(lot.lot_id, 'used')}>
                    Used {lot.used_quantity} {lot.unit}
                  </Button>
                  <Button size="small" onPress={() => onChipClick(lot.lot_id, 'wasted')}>
                    Wasted {lot.wasted_quantity} {lot.unit}
                  </Button>
                </div>
                <p>
                  Remaining:{' '}
                  <strong>
                    {lot.remaining_quantity} {lot.unit || lot.supplier_unit}
                  </strong>
                </p>
                <p className={s.muted}>
                  Approx. packages remaining: {lot.approx_packages_remaining ?? 'Unavailable'}
                </p>
              </div>
            </Panel>
          ))
        ) : (
          <EmptyState title="No packaging information">
            This stock row has no lots to display.
          </EmptyState>
        )}
      </Workspace>
    </ModalDialog>
  );
}
