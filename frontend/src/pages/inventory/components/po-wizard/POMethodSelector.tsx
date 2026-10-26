import { Boxes, Truck } from 'lucide-react';
import { Button } from '../../../../ui/controls';
import { Panel, workspaceStyles as s } from '../../../../ui/workspace';

export type WizardMode = 'supplier' | 'ingredient';
export default function POMethodSelector({
  selectedMode,
  onSelectMode,
}: {
  selectedMode: WizardMode | null;
  onSelectMode: (mode: WizardMode) => void;
}) {
  return (
    <div className={s.grid} role="group" aria-label="Draft building method">
      <Panel title="Forecast-driven" description="Review reorder suggestions grouped by supplier.">
        <Button
          variant={selectedMode === 'supplier' ? 'primary' : 'secondary'}
          aria-pressed={selectedMode === 'supplier'}
          onPress={() => onSelectMode('supplier')}
        >
          <Truck aria-hidden="true" />
          By supplier
        </Button>
      </Panel>
      <Panel
        title="Ingredient-led"
        description="Choose physical pack quantities and compare supplier options."
      >
        <Button
          variant={selectedMode === 'ingredient' ? 'primary' : 'secondary'}
          aria-pressed={selectedMode === 'ingredient'}
          onPress={() => onSelectMode('ingredient')}
        >
          <Boxes aria-hidden="true" />
          By ingredient
        </Button>
      </Panel>
    </div>
  );
}
