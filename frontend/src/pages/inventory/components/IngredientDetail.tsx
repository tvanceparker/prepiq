import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Plus, Save, Trash2 } from 'lucide-react';
import type { Ingredient } from '../../../interfaces/inventory';
import { getSuppliersList } from '../../../api/inventory';
import {
  Badge,
  Button,
  Checkbox,
  ComboBoxField,
  Field,
  Notice,
  SelectField,
  TextareaField,
} from '../../../ui/controls';
import { Panel, workspaceStyles as s } from '../../../ui/workspace';
import { getErrorMessage } from '../../../utils/errors';
import SupplierOfferFields from './SupplierOfferFields';
import styles from '../Catalog.module.css';
export default function IngredientDetail({
  ingredient,
  onSave,
  onDelete,
  hideEditToggle = false,
  forceEditable = false,
}: {
  ingredient: Ingredient;
  onSave: (draft: Ingredient) => Promise<unknown>;
  onDelete: ((id: number) => Promise<unknown>) | null;
  hideEditToggle?: boolean;
  forceEditable?: boolean;
}) {
  const [draft, setDraft] = useState<Ingredient>(() => ({
    ...ingredient,
    suppliers: ingredient.suppliers?.map(item => ({ ...item })) || [],
  }));
  const [editable, setEditable] = useState(forceEditable);
  const [pending, setPending] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const suppliers = useQuery({
    queryKey: ['catalog', 'supplierOptions'],
    queryFn: getSuppliersList,
  });
  useEffect(() => {
    if (!editable)
      setDraft({
        ...ingredient,
        suppliers: ingredient.suppliers?.map(item => ({ ...item })) || [],
      });
  }, [ingredient, editable]);
  const change = (key: string, value: unknown) =>
    setDraft(current => ({ ...current, [key]: value }));
  const changeOffer = (index: number, key: string, value: any) =>
    setDraft(current => ({
      ...current,
      suppliers: current.suppliers?.map((item, i) =>
        i === index ? { ...item, [key]: value } : item
      ),
    }));
  async function save() {
    setPending(true);
    setError(null);
    try {
      await onSave(draft);
      if (!forceEditable) setEditable(false);
    } catch (cause) {
      setError(getErrorMessage(cause));
    } finally {
      setPending(false);
    }
  }
  async function remove() {
    if (!onDelete || !draft.ingredient_id) return;
    setPending(true);
    setError(null);
    try {
      await onDelete(draft.ingredient_id);
    } catch (cause) {
      setError(getErrorMessage(cause));
    } finally {
      setPending(false);
    }
  }
  return (
    <div className={s.stack}>
      <div className={s.between}>
        <div>
          <h2>{draft.name || 'New Ingredient'}</h2>
          <p className={s.muted}>Definitions, policy and supplier packaging.</p>
        </div>
        {!hideEditToggle && (
          <Checkbox selected={editable} onChange={setEditable} disabled={pending}>
            Edit Mode
          </Checkbox>
        )}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <Panel title="Ingredient identity">
        <div className={s.formGrid}>
          <Field
            label="Ingredient name"
            value={draft.name || ''}
            onChange={event => change('name', event.target.value)}
            disabled={!editable || pending}
          />
          <Field
            label="Base unit"
            value={draft.unit || ''}
            onChange={event => change('unit', event.target.value)}
            disabled={!editable || pending}
          />
          <Field
            label="Category"
            value={draft.category || ''}
            onChange={event => change('category', event.target.value)}
            disabled={!editable || pending}
          />
          <SelectField
            label="Replenishment Policy"
            value={draft.policy_type || 'unset'}
            onChange={value => change('policy_type', value === 'unset' ? null : value)}
            disabled={!editable || pending}
            options={[
              { id: 'unset', label: 'Unassigned' },
              ...[
                'fresh_perishable',
                'stable_stocked',
                'recipe_dependent',
                'intermittent_low_turn',
              ].map(id => ({ id, label: id.replaceAll('_', ' ') })),
            ]}
          />
          <SelectField
            label="Policy Assignment"
            value={draft.policy_assignment_mode || 'unset'}
            onChange={value => change('policy_assignment_mode', value === 'unset' ? null : value)}
            disabled={!editable || pending}
            options={[
              { id: 'unset', label: 'Unset' },
              { id: 'system', label: 'System assigned' },
              { id: 'manual', label: 'Manual override' },
            ]}
          />
          <Field
            label="Target Service Level"
            type="number"
            min="0"
            max="0.9999"
            step="0.01"
            value={draft.target_service_level ?? ''}
            onChange={event =>
              change('target_service_level', event.target.value === '' ? null : event.target.value)
            }
            disabled={!editable || pending}
          />
        </div>
        <TextareaField
          label="Policy Override Reason"
          value={draft.policy_override_reason || ''}
          onChange={event => change('policy_override_reason', event.target.value)}
          disabled={!editable || pending}
        />
      </Panel>
      <div className={s.between}>
        <h3>Supplier details</h3>
        <Badge>{draft.suppliers?.length || 0} options</Badge>
      </div>
      {suppliers.error && (
        <Notice tone="error">
          Supplier options could not load.{' '}
          <Button onPress={() => void suppliers.refetch()}>Retry supplier options</Button>
        </Notice>
      )}
      {(draft.suppliers || []).map((offer, index) => {
        const options = (suppliers.data || []).map(item => ({
          id: String(item.supplier_id),
          label: item.name,
        }));
        if (offer.supplier_id && !options.some(item => item.id === String(offer.supplier_id)))
          options.push({
            id: String(offer.supplier_id),
            label: offer.supplier_name || `Saved supplier #${offer.supplier_id}`,
          });
        return (
          <details
            className={styles.offer}
            key={offer.ingredient_supplier_id || `new-${index}`}
            open={!offer.ingredient_supplier_id}
          >
            <summary>
              {offer.supplier_name || `Supplier option ${index + 1}`} ·{' '}
              {offer.preferred ? 'Preferred' : 'Standard'}
            </summary>
            <div className={s.stack}>
              <ComboBoxField
                label="Supplier"
                value={offer.supplier_id ? String(offer.supplier_id) : null}
                options={options}
                disabled={!editable || pending}
                onChange={value => {
                  changeOffer(index, 'supplier_id', value ? Number(value) : null);
                  changeOffer(
                    index,
                    'supplier_name',
                    options.find(item => item.id === value)?.label || ''
                  );
                }}
              />
              <SupplierOfferFields
                value={offer}
                onChange={(key, value) => changeOffer(index, key, value)}
                disabled={!editable || pending}
              />
              <Button
                variant="danger"
                isDisabled={!editable || pending}
                onPress={() =>
                  change(
                    'suppliers',
                    draft.suppliers?.filter((_, i) => i !== index)
                  )
                }
              >
                <Trash2 aria-hidden="true" />
                Remove supplier option
              </Button>
            </div>
          </details>
        );
      })}
      {confirmDelete && (
        <Notice tone="warning">
          Archive this ingredient and its supplier options? Existing receipt and recipe history
          remains available.{' '}
          <Button onPress={() => setConfirmDelete(false)} isDisabled={pending}>
            Keep ingredient
          </Button>
        </Notice>
      )}
      <div className={s.actions}>
        <Button
          isDisabled={!editable || pending}
          onPress={() =>
            change('suppliers', [
              ...(draft.suppliers || []),
              {
                supplier_id: null,
                cost_per_unit: '',
                lead_time_days: 0,
                unit: draft.unit || '',
                pack_size: 1,
                quantity_per_pack_item: 1,
                preferred: false,
              },
            ])
          }
        >
          <Plus aria-hidden="true" />
          Add Supplier Row
        </Button>
        <Button
          variant="primary"
          onPress={save}
          pending={pending}
          isDisabled={!editable || !draft.name?.trim()}
        >
          <Save aria-hidden="true" />
          {pending ? 'Saving…' : 'Save Changes'}
        </Button>
        {onDelete && draft.ingredient_id && (
          <Button
            variant="danger"
            isDisabled={pending}
            onPress={confirmDelete ? remove : () => setConfirmDelete(true)}
          >
            <Trash2 aria-hidden="true" />
            {confirmDelete ? 'Confirm Delete' : 'Delete'}
          </Button>
        )}
      </div>
    </div>
  );
}
