import { useMemo, useState } from 'react';
import { Pencil, Plus, Truck } from 'lucide-react';
import { Badge, Button, Checkbox, Field, Notice, Toast } from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import { getErrorMessage } from '../../utils/errors';
import SupplierDialog from './components/SupplierDialog';
import IngredientDialog from './components/IngredientDialog';
import { GroupedIngredientsAccordion } from './components/IngredientSupplierDetails';
import { useSupplierForm } from './hooks/useSupplierForm';
import styles from './Catalog.module.css';
export default function Suppliers() {
  const form = useSupplierForm();
  const [active, setActive] = useState(true);
  const [search, setSearch] = useState('');
  const [supplierDraft, setSupplierDraft] = useState<Record<string, any> | null>(null);
  const [offerDraft, setOfferDraft] = useState<Record<string, any> | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const suppliers = useMemo(
    () =>
      form.suppliers.filter(
        item =>
          Boolean(item.is_active) === active &&
          [item.name, item.type, item.region, item.contact_info].some(value =>
            String(value || '')
              .toLowerCase()
              .includes(search.trim().toLowerCase())
          )
      ),
    [form.suppliers, active, search]
  );
  const editSupplier = (item: Record<string, any>) => {
    setModalError(null);
    setSupplierDraft({ ...item });
  };
  const editOffer = (item: Record<string, any>) => {
    setModalError(null);
    setOfferDraft({ ...item });
  };
  async function saveSupplier() {
    if (!supplierDraft) return;
    setModalError(null);
    try {
      await form.saveSupplier(supplierDraft);
      setSupplierDraft(null);
      setMessage('Supplier saved successfully.');
    } catch (error) {
      setModalError(getErrorMessage(error));
    }
  }
  async function saveOffer() {
    if (!offerDraft) return;
    setModalError(null);
    try {
      await form.saveIngredientSupplier(offerDraft);
      setOfferDraft(null);
      setMessage('Ingredient supplier details saved successfully.');
    } catch (error) {
      setModalError(getErrorMessage(error));
    }
  }
  return (
    <Workspace>
      <WorkspaceHeader
        title="Suppliers"
        eyebrow="Purchasing relationships"
        description="Maintain supplier contacts, contracts, ingredient costs and ordering cadence."
        actions={
          <Button
            variant="primary"
            onPress={() =>
              editSupplier({ name: '', is_active: true, rating: 5, contract_status: 'Active' })
            }
          >
            <Plus aria-hidden="true" />
            Add Supplier
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat
          label="Active suppliers"
          value={form.suppliers.filter(item => item.is_active).length}
          icon={<Truck />}
        />
        <Stat
          label="Inactive suppliers"
          value={form.suppliers.filter(item => !item.is_active).length}
        />
        <Stat
          label="Ingredient links"
          value={form.suppliers.reduce((sum, item) => sum + (item.ingredients?.length || 0), 0)}
        />
        <Stat label="Visible suppliers" value={suppliers.length} />
      </div>
      <Panel title="Supplier filters">
        <div className={s.row}>
          <Field
            label="Search suppliers"
            type="search"
            value={search}
            onChange={event => setSearch(event.target.value)}
          />
          <Checkbox selected={active} onChange={setActive}>
            Show active suppliers
          </Checkbox>
        </div>
      </Panel>
      {form.loading && <Notice live>Loading suppliers…</Notice>}
      {form.error && (
        <Notice tone="error">
          Suppliers could not load. <Button onPress={() => void form.loadSuppliers()}>Retry</Button>
        </Notice>
      )}
      {!form.loading && !form.error && !suppliers.length && (
        <EmptyState title="No matching suppliers">
          Change the search or active filter, or add a supplier.
        </EmptyState>
      )}
      <div className={styles.cards}>
        {suppliers.map(item => (
          <Panel
            key={item.supplier_id}
            title={item.name}
            actions={
              <Button
                size="small"
                onPress={() => editSupplier(item)}
                aria-label={`Edit ${item.name}`}
              >
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            }
          >
            <div className={s.stack}>
              <div className={s.row}>
                <Badge tone={item.is_active ? 'success' : 'info'}>
                  {item.is_active ? 'Active' : 'Inactive'}
                </Badge>
                {item.contract_status && <Badge>{item.contract_status}</Badge>}
                {item.type && <Badge>{item.type}</Badge>}
                {item.region && <Badge>{item.region}</Badge>}
              </div>
              <p>{item.contact_info || 'No contact information provided.'}</p>
              {item.website && /^https?:\/\//i.test(item.website) && (
                <a href={item.website} target="_blank" rel="noreferrer">
                  Supplier website
                </a>
              )}
              {item.rating != null && (
                <p className={s.muted}>Rating: {Number(item.rating).toFixed(1)} / 5</p>
              )}
              {item.supplier_feedback && <p>{item.supplier_feedback}</p>}
              <GroupedIngredientsAccordion
                ingredients={item.ingredients || []}
                onEdit={offer => editOffer({ ...offer, supplier_id: item.supplier_id })}
              />
              <Button
                onPress={() =>
                  editOffer({
                    supplier_id: item.supplier_id,
                    ingredient_id: null,
                    unit: '',
                    cost_per_unit: '',
                    lead_time_days: 0,
                    pack_size: 1,
                    quantity_per_pack_item: 1,
                    preferred: false,
                  })
                }
              >
                <Plus aria-hidden="true" />
                Add Ingredient Details
              </Button>
            </div>
          </Panel>
        ))}
      </div>
      <SupplierDialog
        open={Boolean(supplierDraft)}
        onClose={() => setSupplierDraft(null)}
        supplier={supplierDraft}
        setSupplier={setSupplierDraft}
        onSave={saveSupplier}
        pending={form.savingSupplier}
        error={modalError}
      />
      <IngredientDialog
        open={Boolean(offerDraft)}
        onClose={() => setOfferDraft(null)}
        ingredient={offerDraft}
        setIngredient={setOfferDraft}
        onSave={saveOffer}
        pending={form.savingIngredient}
        error={modalError}
        ingredientOptions={form.ingredientOptions}
        optionsError={form.ingredientError}
        retryOptions={() => void form.retryIngredients()}
      />
      {message && <Toast message={message} tone="success" onClose={() => setMessage('')} />}
    </Workspace>
  );
}
