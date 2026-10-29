import { Button, ComboBoxField, ModalDialog, Notice } from '../../../ui/controls';
import { workspaceStyles as s } from '../../../ui/workspace';
import SupplierOfferFields from './SupplierOfferFields';
export default function IngredientDialog({
  open,
  onClose,
  ingredient,
  setIngredient,
  onSave,
  pending = false,
  error = null,
  ingredientOptions = [],
  optionsError = null,
  retryOptions = () => {},
}) {
  const change = (key: string, value: any) =>
    setIngredient((current: any) => ({ ...current, [key]: value }));
  const options = ingredientOptions.map(item => ({
    id: String(item.ingredient_id),
    label: item.ingredient_name,
  }));
  if (
    ingredient?.ingredient_id &&
    !options.some(item => item.id === String(ingredient.ingredient_id))
  )
    options.push({
      id: String(ingredient.ingredient_id),
      label: ingredient.ingredient_name || `Saved ingredient #${ingredient.ingredient_id}`,
    });
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title={
        ingredient?.ingredient_supplier_id ? 'Edit Ingredient Details' : 'Add Ingredient Details'
      }
      wide
      pending={pending}
      actions={
        <>
          <Button onPress={onClose} isDisabled={pending}>
            Cancel
          </Button>
          <Button variant="primary" pending={pending} onPress={onSave}>
            Save Ingredient Details
          </Button>
        </>
      }
    >
      <div className={s.stack}>
        {error && <Notice tone="error">{error}</Notice>}
        {optionsError && (
          <Notice tone="error">
            Ingredient options could not load. <Button onPress={retryOptions}>Retry</Button>
          </Notice>
        )}
        <ComboBoxField
          label="Ingredient"
          value={ingredient?.ingredient_id ? String(ingredient.ingredient_id) : null}
          options={options}
          onChange={value => change('ingredient_id', value ? Number(value) : null)}
          disabled={pending}
        />
        <SupplierOfferFields value={ingredient || {}} onChange={change} disabled={pending} />
      </div>
    </ModalDialog>
  );
}
