import { useCallback, useState } from 'react';
import dayjs from 'dayjs';
import { ArrowLeft, Plus, RefreshCw, ShoppingCart, Truck } from 'lucide-react';
import type {
  PurchaseOrder,
  PurchaseOrderStatus,
  IngredientStockLevel,
  IngredientSupplierOption,
} from '../../interfaces/inventory';
import {
  Button,
  Field,
  ModalDialog,
  Notice,
  SelectField,
  TextareaField,
  Toast,
  Badge,
} from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import { usePurchaseOrders, type ReceiptDraft } from './hooks/usePurchaseOrders';
import PurchaseOrderEditor from './components/PurchaseOrderEditor';
import {
  POMethodSelector,
  POSupplierConfig,
  POIngredientBrowser,
  POSupplierReview,
  type WizardMode,
} from './components/po-wizard';
import { getSupplierLabel, formatOrderDateLabel } from './components/purchaseOrderPresentation';

const statuses: Array<{ label: string; value: PurchaseOrderStatus }> = [
  { label: 'Drafts', value: 'cart' },
  { label: 'Pending', value: 'pending' },
  { label: 'Delivered', value: 'delivered' },
];

export default function PurchaseOrders() {
  const [status, setStatus] = useState<PurchaseOrderStatus>('cart');
  const [queueGroupMode, setQueueGroupMode] = useState<'supplier' | 'date'>('supplier');
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [receiptDraft, setReceiptDraft] = useState<ReceiptDraft | null>(null);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState<0 | 1>(0);
  const [wizardMode, setWizardMode] = useState<WizardMode | null>(null);
  const [useCachedForecast, setUseCachedForecast] = useState(true);
  const [horizonDays, setHorizonDays] = useState(7);
  const [selectedIngredient, setSelectedIngredient] = useState<IngredientStockLevel | null>(null);
  const [ingredientSupplier, setIngredientSupplier] = useState<IngredientSupplierOption | null>(
    null
  );
  const [ingredientQty, setIngredientQty] = useState(1);
  const [orderNotes, setOrderNotes] = useState('');
  const actions = usePurchaseOrders({
    status,
    selectedOrderId,
    wizardOpen,
    wizardMode,
    queueGroupMode,
    selectedIngredientId: selectedIngredient?.ingredient_id,
    horizonDays,
    useCachedForecast,
    orderNotes,
    onOrderClosed: id => setSelectedOrderId(current => (current === id ? null : current)),
    onReceiptReceived: () => {
      setSelectedOrderId(null);
      setReceiptDraft(null);
    },
    onDraftsCreated: () => {
      closeWizard();
      setStatus('cart');
    },
  });
  const { setSnackbar } = actions;
  const closeToast = useCallback(
    () => setSnackbar(previous => ({ ...previous, open: false })),
    [setSnackbar]
  );
  function closeWizard() {
    setWizardOpen(false);
    setWizardStep(0);
    setWizardMode(null);
    actions.setSuggestions(null);
    actions.setSelectedItems(new Map());
    setSelectedIngredient(null);
    setIngredientSupplier(null);
    setIngredientQty(1);
    actions.setIngredientCart([]);
    setOrderNotes('');
  }
  function openReceipt(order: PurchaseOrder) {
    actions.receiveOrderMut.reset();
    closeToast();
    setReceiptDraft({
      orderId: order.order_id,
      deliveryDate: dayjs().format('YYYY-MM-DD'),
      items: order.items.map(item => ({
        order_item_id: item.order_item_id,
        ingredient_name: item.ingredient_name,
        quantity_ordered: item.quantity_ordered,
        quantity_received: String(item.quantity_received ?? item.quantity_ordered),
        unit: item.unit,
      })),
    });
  }
  function openPreview(fresh = false) {
    actions.generateMut.reset();
    actions.createFromSuggestionsMut.reset();
    actions.createIngredientOrdersMut.reset();
    actions.setSuggestions(null);
    actions.setSelectedItems(new Map());
    setWizardMode('supplier');
    setWizardStep(1);
    setWizardOpen(true);
    setUseCachedForecast(!fresh);
    if (fresh)
      actions.generateMut.mutate({
        horizonDaysOverride: horizonDays,
        useCachedForecastOverride: false,
      });
  }
  const creating =
    actions.createFromSuggestionsMut.isPending || actions.createIngredientOrdersMut.isPending;
  const canCreate =
    wizardMode === 'supplier'
      ? actions.selectedItems.size > 0 && actions.suggestions?.forecast_usage_action !== 'block'
      : actions.ingredientCart.length > 0;
  const totals = wizardMode === 'supplier' ? actions.reviewTotals : actions.ingredientCartTotals;
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Inventory / Purchasing"
        title="Purchase orders"
        description="Build drafts, submit supplier orders and record what actually arrives."
        actions={
          <>
            <Button onPress={() => openPreview()}>
              <RefreshCw aria-hidden="true" />
              Reorder preview
            </Button>
            <Button
              variant="primary"
              onPress={() => {
                actions.generateMut.reset();
                actions.createFromSuggestionsMut.reset();
                actions.createIngredientOrdersMut.reset();
                setWizardOpen(true);
                setWizardStep(0);
                setWizardMode(null);
              }}
            >
              <Plus aria-hidden="true" />
              New order
            </Button>
          </>
        }
      />
      <div className={s.stats}>
        <Stat
          label="Draft orders"
          value={actions.orderCountsUnavailable ? '—' : actions.orderCountsByStatus.cart}
          detail="Ready to refine"
          icon={<ShoppingCart aria-hidden="true" />}
        />
        <Stat
          label="Pending orders"
          value={actions.orderCountsUnavailable ? '—' : actions.orderCountsByStatus.pending}
          detail="Awaiting receipt"
          icon={<Truck aria-hidden="true" />}
        />
        <Stat
          label="Delivered orders"
          value={actions.orderCountsUnavailable ? '—' : actions.orderCountsByStatus.delivered}
          detail="Retained receipt ledger"
        />
        <Stat
          label="Suppliers in this view"
          value={
            actions.isLoading || actions.ordersError
              ? '—'
              : new Set(actions.orders.map(order => order.supplier_id ?? 'unspecified')).size
          }
          detail="Grouped from the selected queue"
        />
      </div>
      {actions.orderCountsError && (
        <Notice tone="warning">
          Some order counts are unavailable. Open and refresh the affected status queue to retry.
        </Notice>
      )}
      <div className={s.tabs} role="group" aria-label="Order status">
        {statuses.map(tab => (
          <Button
            key={tab.value}
            variant={status === tab.value ? 'primary' : 'ghost'}
            aria-pressed={status === tab.value}
            onPress={() => {
              setStatus(tab.value);
              setSelectedOrderId(null);
            }}
          >
            {tab.label}{' '}
            <Badge>
              {actions.orderCountsUnavailable ? '—' : actions.orderCountsByStatus[tab.value]}
            </Badge>
          </Button>
        ))}
      </div>
      <div className={s.split}>
        <Panel
          title="Order queue"
          description={actions.queueHelperText}
          actions={
            <Button
              iconOnly
              variant="ghost"
              aria-label="Refresh orders"
              onPress={() => {
                void actions.reloadOrders();
              }}
            >
              <RefreshCw aria-hidden="true" />
            </Button>
          }
          flush
        >
          <div className={s.panelBody}>
            <SelectField
              label="Group orders"
              value={queueGroupMode}
              onChange={value => setQueueGroupMode(value as 'supplier' | 'date')}
              options={[
                { id: 'supplier', label: 'By supplier' },
                { id: 'date', label: 'By order date' },
              ]}
            />
          </div>
          {actions.isLoading ? (
            <p className={s.empty} role="status">
              Loading orders…
            </p>
          ) : actions.ordersError ? (
            <div className={s.panelBody}>
              <Notice tone="error">
                Orders could not be loaded.{' '}
                <Button
                  onPress={() => {
                    void actions.reloadOrders();
                  }}
                >
                  Retry orders
                </Button>
              </Notice>
            </div>
          ) : actions.queueSections.length ? (
            actions.queueSections.map(section => (
              <section key={section.key} aria-label={section.label}>
                <h3 className={s.groupLabel}>{section.label}</h3>
                {section.orders.map(order => (
                  <button
                    type="button"
                    key={order.order_id}
                    className={s.queueButton}
                    aria-pressed={selectedOrderId === order.order_id}
                    onClick={() => setSelectedOrderId(order.order_id)}
                  >
                    <span className={s.between}>
                      <strong>PO #{order.order_id}</strong>
                      <strong>${Number(order.total_order_price || 0).toFixed(2)}</strong>
                    </span>
                    <span>{getSupplierLabel(order.supplier_name, order.supplier_id)}</span>
                    <span className={s.muted}>
                      {order.items.length} lines · {formatOrderDateLabel(order.order_date)}
                    </span>
                  </button>
                ))}
              </section>
            ))
          ) : (
            <EmptyState title={`No ${status === 'cart' ? 'draft' : status} orders`}>
              Use New order to build a draft, or switch queues to review another status.
            </EmptyState>
          )}
        </Panel>
        {actions.selectedOrder ? (
          <PurchaseOrderEditor
            key={actions.selectedOrder.order_id}
            order={actions.selectedOrder}
            ingredientNames={actions.ingredientNames}
            actions={actions}
            onClose={() => setSelectedOrderId(null)}
            onReceive={openReceipt}
          />
        ) : (
          <Panel>
            <EmptyState title="Select an order">
              Open a draft to edit its lines, a pending order to receive it, or a delivered order to
              review its receipt.
            </EmptyState>
          </Panel>
        )}
      </div>
      <ModalDialog
        open={wizardOpen}
        onClose={closeWizard}
        title={
          wizardStep === 0
            ? 'Create a purchase order'
            : wizardMode === 'supplier'
              ? 'Supplier reorder workspace'
              : 'Ingredient order workspace'
        }
        wide
        pending={creating || actions.generateMut.isPending}
        actions={
          <>
            <Button onPress={closeWizard} isDisabled={creating || actions.generateMut.isPending}>
              Cancel
            </Button>
            {wizardStep === 1 && (
              <Button
                onPress={() => setWizardStep(0)}
                isDisabled={creating || actions.generateMut.isPending}
              >
                <ArrowLeft aria-hidden="true" />
                Back
              </Button>
            )}
            {wizardStep === 0 ? (
              <Button variant="primary" onPress={() => setWizardStep(1)} isDisabled={!wizardMode}>
                Continue
              </Button>
            ) : (
              <Button
                variant="primary"
                pending={creating}
                isDisabled={!canCreate || actions.generateMut.isPending}
                onPress={() => {
                  if (wizardMode === 'supplier') actions.createFromSuggestionsMut.mutate();
                  else actions.createIngredientOrdersMut.mutate();
                }}
              >
                {creating ? 'Saving drafts…' : 'Save draft orders'}
              </Button>
            )}
          </>
        }
      >
        <Workspace>
          {wizardStep === 0 ? (
            <POMethodSelector selectedMode={wizardMode} onSelectMode={setWizardMode} />
          ) : (
            <>
              <fieldset disabled={creating} className={s.stack}>
                {actions.creationError && <Notice tone="error">{actions.creationError}</Notice>}
                {wizardMode === 'supplier' && actions.previewError && (
                  <Notice tone="error">{actions.previewError}</Notice>
                )}
                {actions.stockError && (
                  <Notice tone="error">
                    Ingredients could not be loaded.{' '}
                    <Button
                      onPress={() => {
                        void actions.reloadStock();
                      }}
                    >
                      Retry ingredients
                    </Button>
                  </Notice>
                )}
                {actions.suppliersError && (
                  <Notice tone="error">
                    Supplier options could not be loaded.{' '}
                    <Button
                      onPress={() => {
                        void actions.reloadSuppliers();
                      }}
                    >
                      Retry supplier options
                    </Button>
                  </Notice>
                )}
                {actions.lastEodError && (
                  <Notice tone="warning">
                    The last finalized EOD date could not be loaded. The selected forecast request
                    will still report its source and availability.
                  </Notice>
                )}
                {wizardMode === 'supplier' ? (
                  <>
                    <POSupplierConfig
                      useCachedForecast={useCachedForecast}
                      setUseCachedForecast={setUseCachedForecast}
                      horizonDays={horizonDays}
                      setHorizonDays={setHorizonDays}
                      lastEodDate={actions.lastEodData?.last_eod_run_date}
                      onGenerate={() => actions.generateMut.mutate({})}
                      onGenerateFresh={() => {
                        setUseCachedForecast(false);
                        actions.generateMut.mutate({
                          horizonDaysOverride: horizonDays,
                          useCachedForecastOverride: false,
                        });
                      }}
                      isGenerating={actions.generateMut.isPending}
                    />
                    {actions.suggestions ? (
                      <POSupplierReview
                        suggestions={actions.suggestions}
                        selectedItems={actions.selectedItems}
                        setSelectedItems={actions.setSelectedItems}
                        disabled={creating}
                      />
                    ) : (
                      <EmptyState title="Generate a reorder preview">
                        Choose the forecast source and planning horizon above.
                      </EmptyState>
                    )}
                  </>
                ) : (
                  <POIngredientBrowser
                    stockLevels={actions.stockLevels}
                    stockLoading={actions.stockLoading}
                    selectedIngredient={selectedIngredient}
                    setSelectedIngredient={setSelectedIngredient}
                    ingredientSuppliers={actions.ingredientSuppliers}
                    suppliersLoading={actions.suppliersLoading}
                    ingredientSupplier={ingredientSupplier}
                    setIngredientSupplier={setIngredientSupplier}
                    ingredientQty={ingredientQty}
                    setIngredientQty={setIngredientQty}
                    cartItems={actions.ingredientCart}
                    onAddToCart={actions.upsertIngredientCartItem}
                    onUpdateCartItemQty={actions.updateCartItemQty}
                    onRemoveCartItem={actions.removeCartItem}
                  />
                )}
                <TextareaField
                  label="Order notes (optional)"
                  value={orderNotes}
                  onChange={event => setOrderNotes(event.target.value)}
                  disabled={creating}
                />
              </fieldset>
              <Panel>
                <div className={s.between}>
                  <p>
                    {totals.itemCount} lines · {totals.supplierCount} suppliers
                  </p>
                  <strong className={s.statValue}>${totals.total.toFixed(2)}</strong>
                </div>
              </Panel>
            </>
          )}
        </Workspace>
      </ModalDialog>
      <ModalDialog
        open={Boolean(receiptDraft)}
        onClose={() => setReceiptDraft(null)}
        title={receiptDraft ? `Receive PO #${receiptDraft.orderId}` : 'Receive order'}
        wide
        pending={actions.receiveOrderMut.isPending}
        actions={
          <>
            <Button
              onPress={() => setReceiptDraft(null)}
              isDisabled={actions.receiveOrderMut.isPending}
            >
              Cancel
            </Button>
            <Button
              onPress={() =>
                setReceiptDraft(
                  previous =>
                    previous && {
                      ...previous,
                      items: previous.items.map(item => ({
                        ...item,
                        quantity_received: String(item.quantity_ordered),
                      })),
                    }
                )
              }
              isDisabled={actions.receiveOrderMut.isPending}
            >
              Reset to ordered
            </Button>
            <Button
              variant="primary"
              type="submit"
              form="purchase-order-receipt"
              pending={actions.receiveOrderMut.isPending}
            >
              {actions.receiveOrderMut.isPending ? 'Receiving…' : 'Confirm receipt'}
            </Button>
          </>
        }
      >
        {receiptDraft && (
          <Workspace>
            <Notice>
              Record the physical quantities that arrived. The receipt updates stock and retains any
              variance from the order.
            </Notice>
            {actions.receiptError && <Notice tone="error">{actions.receiptError}</Notice>}
            {!actions.receiptError &&
              actions.snackbar.open &&
              actions.snackbar.severity === 'warning' && (
                <Notice tone="warning" live>
                  {actions.snackbar.message}
                </Notice>
              )}
            <form
              id="purchase-order-receipt"
              className={s.stack}
              onSubmit={event => {
                event.preventDefault();
                actions.submitReceipt(receiptDraft);
              }}
            >
              <Field
                label="Actual delivery date"
                type="date"
                required
                value={receiptDraft.deliveryDate}
                disabled={actions.receiveOrderMut.isPending}
                onChange={event =>
                  setReceiptDraft(
                    previous => previous && { ...previous, deliveryDate: event.target.value }
                  )
                }
              />
              {receiptDraft.items.map(item => (
                <Panel
                  key={item.order_item_id}
                  title={item.ingredient_name}
                  description={`Ordered ${item.quantity_ordered} ${item.unit}`}
                >
                  <Field
                    label={`Received ${item.ingredient_name} (${item.unit})`}
                    type="number"
                    min="0"
                    step="any"
                    required
                    value={item.quantity_received}
                    disabled={actions.receiveOrderMut.isPending}
                    onChange={event => {
                      const value = event.target.value;
                      setReceiptDraft(
                        previous =>
                          previous && {
                            ...previous,
                            items: previous.items.map(line =>
                              line.order_item_id === item.order_item_id
                                ? { ...line, quantity_received: value }
                                : line
                            ),
                          }
                      );
                    }}
                  />
                </Panel>
              ))}
            </form>
          </Workspace>
        )}
      </ModalDialog>
      {actions.snackbar.open && !wizardOpen && !receiptDraft && (
        <Toast
          message={actions.snackbar.message}
          tone={actions.snackbar.severity}
          onClose={closeToast}
        />
      )}
    </Workspace>
  );
}
