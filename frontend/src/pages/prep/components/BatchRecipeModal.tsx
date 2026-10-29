import type { Dispatch, SetStateAction } from 'react';
import type { BatchRecipe, BatchRecipeFormState, IngredientOption } from '../../../interfaces/prep';
import { Button, ModalDialog, Notice } from '../../../ui/controls';
import BatchRecipeDetail from './BatchRecipeDetail';
interface Props {
  open: boolean;
  onClose: () => void;
  form: BatchRecipeFormState;
  setForm: Dispatch<SetStateAction<BatchRecipeFormState>>;
  ingredients: IngredientOption[];
  batches: BatchRecipe[];
  onSubmit: () => void;
  pending?: boolean;
  error?: string | null;
  optionsError?: boolean;
  retryOptions?: () => void;
}
export default function BatchRecipeModal({
  open,
  onClose,
  form,
  setForm,
  ingredients,
  batches,
  onSubmit,
  pending,
  error,
  optionsError,
  retryOptions,
}: Props) {
  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title="New Batch Recipe"
      wide
      pending={pending}
      actions={
        <>
          <Button isDisabled={pending} onPress={onClose}>
            Cancel
          </Button>
          <Button variant="primary" pending={pending} onPress={onSubmit}>
            Create Batch Recipe
          </Button>
        </>
      }
    >
      {error && <Notice tone="error">{error}</Notice>}
      {optionsError && (
        <Notice tone="error">
          Some component options could not load.{' '}
          <Button onPress={retryOptions}>Retry options</Button>
        </Notice>
      )}
      <BatchRecipeDetail
        recipeForm={form}
        setRecipeForm={setForm}
        ingredients={ingredients}
        batches={batches}
        pending={pending}
      />
    </ModalDialog>
  );
}
