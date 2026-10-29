import type { FilterButtonsProps } from '../interfaces/ui';
import { Button } from '../ui/controls';
import { workspaceStyles as s } from '../ui/workspace';
export default function FilterButtons<T extends string | number>({
  items,
  selectedItems,
  setSelectedItems,
  label = 'Filter items',
  allLabel = 'All items',
}: FilterButtonsProps<T>) {
  const all = items.length > 0 && items.every(item => selectedItems.includes(item.id));
  return (
    <fieldset className={s.stack}>
      <legend>{label}</legend>
      <div className={s.actions}>
        <Button
          size="small"
          variant={all ? 'primary' : 'secondary'}
          aria-pressed={all}
          onPress={() => setSelectedItems(all ? [] : items.map(item => item.id))}
        >
          {allLabel}
        </Button>
        {items.map(item => (
          <Button
            key={item.id}
            size="small"
            aria-pressed={selectedItems.includes(item.id)}
            variant={selectedItems.includes(item.id) ? 'primary' : 'secondary'}
            onPress={() =>
              setSelectedItems(
                selectedItems.includes(item.id)
                  ? selectedItems.filter(id => id !== item.id)
                  : [...selectedItems, item.id]
              )
            }
          >
            {item.name}
          </Button>
        ))}
      </div>
    </fieldset>
  );
}
