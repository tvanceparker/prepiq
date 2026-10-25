import React, { useEffect, useState, useCallback } from 'react';
import {
  Box,
  Paper,
  Stack,
  Typography,
  Tabs,
  Tab,
  Divider,
  Button,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Table,
  TableHead,
  TableRow,
  TableCell,
  TableBody,
  Snackbar,
  Alert,
  Chip,
  CircularProgress,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import ShoppingCartIcon from '@mui/icons-material/ShoppingCart';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import RemoveIcon from '@mui/icons-material/Remove';
import dayjs from 'dayjs';
import type {
  PurchaseOrder,
  PurchaseOrderStatus,
  IngredientStockLevel,
  IngredientSupplierOption,
} from '../../interfaces/inventory';
import {
  usePurchaseOrders,
  getSupplierGroupKey,
  getForecastSourceLabel,
  type ReceiptDraft,
} from './hooks/usePurchaseOrders';
import PurchaseOrderEditor from './components/PurchaseOrderEditor';
import {
  POMethodSelector,
  POSupplierConfig,
  POIngredientBrowser,
  POSupplierReview,
  WizardMode,
} from './components/po-wizard';

const statusTabs: { label: string; value: PurchaseOrderStatus }[] = [
  { label: 'Drafts', value: 'cart' },
  { label: 'Pending', value: 'pending' },
  { label: 'Delivered', value: 'delivered' },
];

type WizardStep = 0 | 1;
type QueueGroupMode = 'supplier' | 'date';

export default function PurchaseOrders() {
  const [status, setStatus] = useState<PurchaseOrderStatus>('cart');
  const [queueGroupMode, setQueueGroupMode] = useState<QueueGroupMode>('supplier');
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [receiptDraft, setReceiptDraft] = useState<ReceiptDraft | null>(null);

  // Wizard State
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState<WizardStep>(0);
  const [wizardMode, setWizardMode] = useState<WizardMode | null>(null);

  // Supplier mode state
  const [useCachedForecast, setUseCachedForecast] = useState(true);
  const [horizonDays, setHorizonDays] = useState(7);
  const [expandedSuppliers, setExpandedSuppliers] = useState<Set<string>>(new Set());

  // Ingredient mode state
  const [selectedIngredient, setSelectedIngredient] = useState<IngredientStockLevel | null>(null);
  const [ingredientSupplier, setIngredientSupplier] = useState<IngredientSupplierOption | null>(
    null
  );
  const [ingredientQty, setIngredientQty] = useState(1);

  // Notes & Snackbar
  const [orderNotes, setOrderNotes] = useState('');
  const purchaseOrders = usePurchaseOrders({
    status,
    selectedOrderId,
    wizardOpen,
    wizardMode,
    queueGroupMode,
    selectedIngredientId: selectedIngredient?.ingredient_id,
    horizonDays,
    useCachedForecast,
    orderNotes,
    onOrderClosed: orderId => setSelectedOrderId(current => (current === orderId ? null : current)),
    onReceiptReceived: () => {
      setSelectedOrderId(null);
      setReceiptDraft(null);
    },
    onDraftsCreated: () => {
      closeWizard();
      setStatus('cart');
    },
  });
  const {
    orders,
    isLoading,
    ordersError,
    reloadOrders,
    ingredientNames,
    selectedOrder,
    orderCountsByStatus,
    stockLevels,
    stockLoading,
    lastEodData,
    ingredientSuppliers,
    suppliersLoading,
    suggestions,
    setSuggestions,
    selectedItems,
    setSelectedItems,
    ingredientCart,
    setIngredientCart,
    snackbar,
    setSnackbar,
    submitReceipt,
    reviewTotals,
    supplierSidebarGroups,
    ingredientCartTotals,
    ingredientSidebarGroups,
    queueSections,
    queueHelperText,
    upsertIngredientCartItem,
    updateCartItemQty,
    removeCartItem,
    updateSuggestedItemQty,
    removeSuggestedItem,
    receiveOrderMut,
    generateMut,
    createFromSuggestionsMut,
    createIngredientOrdersMut,
  } = purchaseOrders;
  const setSelectedOrder = (order: PurchaseOrder | null) =>
    setSelectedOrderId(order?.order_id ?? null);

  useEffect(() => {
    setExpandedSuppliers(
      new Set(suggestions?.suggestions.map(group => getSupplierGroupKey(group.supplier_id)) || [])
    );
  }, [suggestions]);

  // Wizard helpers
  const closeWizard = useCallback(() => {
    setWizardOpen(false);
    setWizardStep(0);
    setWizardMode(null);
    setSuggestions(null);
    setSelectedItems(new Map());
    setSelectedIngredient(null);
    setIngredientSupplier(null);
    setIngredientQty(1);
    setIngredientCart([]);
    setOrderNotes('');
  }, [setIngredientCart, setSelectedItems, setSuggestions]);

  const openReceiptDialog = useCallback((order: PurchaseOrder) => {
    setReceiptDraft({
      orderId: order.order_id,
      deliveryDate: dayjs().format('YYYY-MM-DD'),
      items: order.items.map(item => ({
        order_item_id: item.order_item_id,
        ingredient_name: item.ingredient_name,
        quantity_ordered: item.quantity_ordered,
        quantity_received:
          item.quantity_received !== null && item.quantity_received !== undefined
            ? String(item.quantity_received)
            : String(item.quantity_ordered),
        unit: item.unit,
      })),
    });
  }, []);

  const closeReceiptDialog = useCallback(() => {
    setReceiptDraft(null);
  }, []);

  const updateReceiptDraftItem = useCallback((orderItemId: number, value: string) => {
    setReceiptDraft(prev => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map(item =>
          item.order_item_id === orderItemId ? { ...item, quantity_received: value } : item
        ),
      };
    });
  }, []);

  const resetReceiptDraftToOrdered = useCallback(() => {
    setReceiptDraft(prev => {
      if (!prev) return prev;
      return {
        ...prev,
        items: prev.items.map(item => ({
          ...item,
          quantity_received: String(item.quantity_ordered),
        })),
      };
    });
  }, []);

  const openSupplierPreviewWizard = useCallback(() => {
    setWizardOpen(true);
    setWizardStep(1);
    setWizardMode('supplier');
  }, []);

  const openReorderPreviewWorkspace = useCallback(() => {
    setUseCachedForecast(true);
    setSuggestions(null);
    setSelectedItems(new Map());
    setExpandedSuppliers(new Set());
    openSupplierPreviewWizard();
  }, [openSupplierPreviewWizard, setSelectedItems, setSuggestions]);

  const handleRunFreshReorderPreview = useCallback(() => {
    setUseCachedForecast(false);
    setSuggestions(null);
    setSelectedItems(new Map());
    setExpandedSuppliers(new Set());
    openSupplierPreviewWizard();
    generateMut.mutate({
      horizonDaysOverride: horizonDays,
      useCachedForecastOverride: false,
    });
  }, [generateMut, horizonDays, openSupplierPreviewWizard, setSelectedItems, setSuggestions]);

  // Navigation helpers
  const canProceed = () => {
    if (wizardStep === 0) return wizardMode !== null;
    if (wizardMode === 'supplier') return selectedItems.size > 0;
    if (wizardMode === 'ingredient') return ingredientCart.length > 0;
    return true;
  };

  const handleNext = () => {
    if (wizardStep === 0) setWizardStep(1);
  };

  const handleBack = () => {
    if (wizardStep === 1) {
      setWizardStep(0);
      setSuggestions(null);
    }
  };

  const handleCreate = () => {
    if (wizardMode === 'supplier') createFromSuggestionsMut.mutate();
    else createIngredientOrdersMut.mutate();
  };

  const wizardDescriptor =
    wizardStep === 0
      ? 'Choose a draft-building method, then move into a focused order workspace.'
      : wizardMode === 'supplier'
        ? 'Review forecast-driven lines on the left while the live draft and totals stay anchored on the right.'
        : 'Assemble a supplier-grouped draft with ingredient-level control before you save it.';

  const renderWizardMainContent = () => {
    if (wizardStep === 0) {
      return <POMethodSelector selectedMode={wizardMode} onSelectMode={setWizardMode} />;
    }

    if (wizardMode === 'supplier') {
      return (
        <Stack spacing={3}>
          <POSupplierConfig
            useCachedForecast={useCachedForecast}
            setUseCachedForecast={setUseCachedForecast}
            horizonDays={horizonDays}
            setHorizonDays={setHorizonDays}
            lastEodDate={lastEodData?.last_eod_run_date}
            onGenerate={() => generateMut.mutate({})}
            onGenerateFresh={handleRunFreshReorderPreview}
            isGenerating={generateMut.isPending}
          />

          {suggestions ? (
            suggestions.all_items.length > 0 ? (
              <POSupplierReview
                suggestions={suggestions}
                selectedItems={selectedItems}
                setSelectedItems={setSelectedItems}
                expandedSuppliers={expandedSuppliers}
                setExpandedSuppliers={setExpandedSuppliers}
                orderNotes={orderNotes}
                setOrderNotes={setOrderNotes}
                showSummary={false}
                showNotes={false}
                title="Generated Suggestions"
                maxHeight={480}
              />
            ) : (
              <Paper variant="outlined" sx={{ p: 3, bgcolor: 'background.default' }}>
                <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>
                  No reorder suggestions were generated
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  That usually means current stock stayed above reorder points for this horizon, or
                  the forecast did not produce enough projected demand to trigger an order.
                </Typography>
                {suggestions.forecast_status_message && (
                  <Typography variant="body2" color="warning.main" sx={{ mt: 1.5 }}>
                    {suggestions.forecast_status_message}
                  </Typography>
                )}
              </Paper>
            )
          ) : (
            <Paper variant="outlined" sx={{ p: 3, bgcolor: 'background.default' }}>
              <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>
                Suggestions will appear here
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Generate supplier recommendations, then refine quantities on the left while the
                draft stays visible on the right.
              </Typography>
            </Paper>
          )}
        </Stack>
      );
    }

    if (wizardMode === 'ingredient') {
      return (
        <POIngredientBrowser
          stockLevels={stockLevels}
          stockLoading={stockLoading}
          selectedIngredient={selectedIngredient}
          setSelectedIngredient={setSelectedIngredient}
          ingredientSuppliers={ingredientSuppliers}
          suppliersLoading={suppliersLoading}
          ingredientSupplier={ingredientSupplier}
          setIngredientSupplier={setIngredientSupplier}
          ingredientQty={ingredientQty}
          setIngredientQty={setIngredientQty}
          cartItems={ingredientCart}
          onAddToCart={upsertIngredientCartItem}
          onUpdateCartItemQty={updateCartItemQty}
          onRemoveCartItem={removeCartItem}
        />
      );
    }

    return null;
  };

  const renderBuilderSidebar = () => {
    if (!wizardMode) return null;

    const isSupplier = wizardMode === 'supplier';
    const hasItems = isSupplier
      ? supplierSidebarGroups.length > 0
      : ingredientSidebarGroups.length > 0;
    const totals = isSupplier ? reviewTotals : ingredientCartTotals;

    return (
      <Paper
        variant="outlined"
        sx={{
          p: 2.5,
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          bgcolor: 'background.paper',
        }}
      >
        <Stack spacing={1.5} sx={{ mb: 2 }}>
          <Stack direction="row" justifyContent="space-between" alignItems="center">
            <Box>
              <Typography variant="subtitle1" fontWeight={700}>
                Current Draft
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {isSupplier
                  ? 'Selected from supplier recommendations'
                  : 'Items grouped by supplier as you build the order'}
              </Typography>
            </Box>
            {isSupplier && suggestions && (
              <Stack alignItems="flex-end" spacing={0.5}>
                <Chip
                  size="small"
                  label={`${getForecastSourceLabel(suggestions)} · ${suggestions.horizon_days}d`}
                  variant="outlined"
                  color={suggestions.forecast_status === 'ready' ? 'primary' : 'warning'}
                />
                {suggestions.forecast_status_message && (
                  <Typography variant="caption" color="warning.main" sx={{ maxWidth: 240 }}>
                    {suggestions.forecast_status_message}
                  </Typography>
                )}
              </Stack>
            )}
          </Stack>

          <Stack direction="row" spacing={1}>
            <Paper variant="outlined" sx={{ p: 1.25, flex: 1, bgcolor: 'background.default' }}>
              <Typography variant="caption" color="text.secondary">
                Items
              </Typography>
              <Typography variant="h6" fontWeight={700}>
                {totals.itemCount}
              </Typography>
            </Paper>
            <Paper variant="outlined" sx={{ p: 1.25, flex: 1, bgcolor: 'background.default' }}>
              <Typography variant="caption" color="text.secondary">
                Suppliers
              </Typography>
              <Typography variant="h6" fontWeight={700}>
                {totals.supplierCount}
              </Typography>
            </Paper>
            <Paper variant="outlined" sx={{ p: 1.25, flex: 1, bgcolor: 'background.default' }}>
              <Typography variant="caption" color="text.secondary">
                Total
              </Typography>
              <Typography variant="h6" fontWeight={700} color="primary.main">
                ${totals.total.toFixed(2)}
              </Typography>
            </Paper>
          </Stack>
        </Stack>

        <Box sx={{ flex: 1, overflow: 'auto', pr: 0.5 }}>
          {!hasItems ? (
            <Paper
              variant="outlined"
              sx={{
                p: 3,
                textAlign: 'center',
                color: 'text.secondary',
                bgcolor: 'background.default',
              }}
            >
              <ShoppingCartIcon sx={{ fontSize: 36, mb: 1, opacity: 0.45 }} />
              <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 0.5 }}>
                No items in the draft yet
              </Typography>
              <Typography variant="body2">
                {isSupplier
                  ? 'Generate suggestions and choose the items you want to turn into draft purchase orders.'
                  : 'Pick an ingredient, choose a supplier, and add quantities. The draft stays here while you work.'}
              </Typography>
            </Paper>
          ) : isSupplier ? (
            <Stack spacing={1.5}>
              {supplierSidebarGroups.map(group => (
                <Paper key={group.supplierId} variant="outlined" sx={{ p: 1.5 }}>
                  <Stack
                    direction="row"
                    justifyContent="space-between"
                    alignItems="center"
                    sx={{ mb: 1 }}
                  >
                    <Typography variant="subtitle2" fontWeight={700}>
                      {group.supplierName}
                    </Typography>
                    <Typography variant="body2" color="primary.main" fontWeight={700}>
                      ${group.total.toFixed(2)}
                    </Typography>
                  </Stack>
                  <Stack spacing={1}>
                    {group.items.map(item => (
                      <Paper
                        key={item.key}
                        variant="outlined"
                        sx={{ p: 1.25, bgcolor: 'background.default' }}
                      >
                        <Stack direction="row" spacing={1} alignItems="center">
                          <Box sx={{ flex: 1 }}>
                            <Typography variant="body2" fontWeight={600}>
                              {item.ingredientName}
                            </Typography>
                            <Typography variant="caption" color="text.secondary">
                              ${item.unitPrice.toFixed(2)} per {item.unit}
                            </Typography>
                          </Box>
                          <Stack direction="row" spacing={0.25} alignItems="center">
                            <IconButton
                              size="small"
                              onClick={() =>
                                updateSuggestedItemQty(
                                  group.supplierId,
                                  item.ingredientId,
                                  item.quantity - 1
                                )
                              }
                            >
                              <RemoveIcon fontSize="small" />
                            </IconButton>
                            <Typography sx={{ minWidth: 34, textAlign: 'center' }}>
                              {item.quantity}
                            </Typography>
                            <IconButton
                              size="small"
                              onClick={() =>
                                updateSuggestedItemQty(
                                  group.supplierId,
                                  item.ingredientId,
                                  item.quantity + 1
                                )
                              }
                            >
                              <AddIcon fontSize="small" />
                            </IconButton>
                          </Stack>
                          <Typography variant="body2" sx={{ minWidth: 82, textAlign: 'right' }}>
                            ${item.lineTotal.toFixed(2)}
                          </Typography>
                          <IconButton
                            size="small"
                            color="error"
                            onClick={() => removeSuggestedItem(group.supplierId, item.ingredientId)}
                          >
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </Stack>
                      </Paper>
                    ))}
                  </Stack>
                </Paper>
              ))}
            </Stack>
          ) : (
            <Stack spacing={1.5}>
              {ingredientSidebarGroups.map(group => (
                <Paper key={group.supplierId} variant="outlined" sx={{ p: 1.5 }}>
                  <Stack
                    direction="row"
                    justifyContent="space-between"
                    alignItems="center"
                    sx={{ mb: 1 }}
                  >
                    <Box>
                      <Typography variant="subtitle2" fontWeight={700}>
                        {group.supplierName}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        Lead time: {group.leadTime} day{group.leadTime === 1 ? '' : 's'}
                      </Typography>
                    </Box>
                  </Stack>
                  <Stack spacing={1}>
                    {group.items.map(item => (
                      <Paper
                        key={`${item.ingredientId}-${item.supplierId}`}
                        variant="outlined"
                        sx={{ p: 1.25, bgcolor: 'background.default' }}
                      >
                        <Stack direction="row" spacing={1} alignItems="center">
                          <Box sx={{ flex: 1 }}>
                            <Typography variant="body2" fontWeight={600}>
                              {item.ingredientName}
                            </Typography>
                            <Typography variant="caption" color="text.secondary">
                              {item.quantity * item.packSize} {item.packUnit}
                            </Typography>
                          </Box>
                          <Stack direction="row" spacing={0.25} alignItems="center">
                            <IconButton
                              size="small"
                              onClick={() =>
                                updateCartItemQty(
                                  item.ingredientId,
                                  item.supplierId,
                                  item.quantity - 1
                                )
                              }
                            >
                              <RemoveIcon fontSize="small" />
                            </IconButton>
                            <Typography sx={{ minWidth: 34, textAlign: 'center' }}>
                              {item.quantity}
                            </Typography>
                            <IconButton
                              size="small"
                              onClick={() =>
                                updateCartItemQty(
                                  item.ingredientId,
                                  item.supplierId,
                                  item.quantity + 1
                                )
                              }
                            >
                              <AddIcon fontSize="small" />
                            </IconButton>
                          </Stack>
                          <Typography variant="body2" sx={{ minWidth: 82, textAlign: 'right' }}>
                            ${item.lineTotal.toFixed(2)}
                          </Typography>
                          <IconButton
                            size="small"
                            color="error"
                            onClick={() => removeCartItem(item.ingredientId, item.supplierId)}
                          >
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </Stack>
                      </Paper>
                    ))}
                  </Stack>
                </Paper>
              ))}
            </Stack>
          )}
        </Box>

        <Box sx={{ pt: 2 }}>
          <TextField
            fullWidth
            label="Order Notes (optional)"
            value={orderNotes}
            onChange={e => setOrderNotes(e.target.value)}
            multiline
            rows={3}
          />
        </Box>
      </Paper>
    );
  };

  return (
    <Box sx={{ p: 3, bgcolor: 'background.default' }}>
      <Paper
        elevation={0}
        sx={{
          mb: 2.5,
          p: { xs: 2.5, md: 3 },
          borderRadius: 4,
          position: 'relative',
          overflow: 'hidden',
          color: 'common.white',
          background: 'linear-gradient(135deg, #8a3b12 0%, #c65a18 45%, #f4a340 100%)',
        }}
      >
        <Box
          sx={{
            position: 'absolute',
            inset: 0,
            background:
              'radial-gradient(circle at top right, rgba(255,255,255,0.22), transparent 35%), radial-gradient(circle at bottom left, rgba(120,53,15,0.45), transparent 40%)',
          }}
        />
        <Stack
          direction={{ xs: 'column', lg: 'row' }}
          justifyContent="space-between"
          spacing={3}
          sx={{ position: 'relative' }}
        >
          <Box sx={{ maxWidth: 760 }}>
            <Typography variant="overline" sx={{ letterSpacing: 1.6, opacity: 0.88 }}>
              Inventory Workspace
            </Typography>
            <Typography variant="h3" sx={{ mt: 0.5, fontWeight: 800, lineHeight: 1.05 }}>
              Purchase Orders
            </Typography>
            <Typography variant="body1" sx={{ mt: 1.25, maxWidth: 620, opacity: 0.92 }}>
              Build draft orders, review supplier context in one place, and only submit when the
              order is actually ready to place.
            </Typography>
            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mt: 2.25 }}>
              <Chip
                label={`${orderCountsByStatus.cart} drafts`}
                sx={{ bgcolor: 'rgba(255,255,255,0.16)', color: 'common.white' }}
              />
              <Chip
                label={`${orderCountsByStatus.pending} pending`}
                sx={{ bgcolor: 'rgba(255,255,255,0.16)', color: 'common.white' }}
              />
              <Chip
                label={`${orderCountsByStatus.delivered} delivered`}
                sx={{ bgcolor: 'rgba(255,255,255,0.16)', color: 'common.white' }}
              />
            </Stack>
          </Box>

          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            spacing={1.5}
            alignItems={{ sm: 'flex-start' }}
            sx={{ minWidth: { lg: 340 } }}
          >
            <Button
              variant="outlined"
              size="large"
              startIcon={<PlayArrowIcon />}
              onClick={openReorderPreviewWorkspace}
              disabled={generateMut.isPending}
              sx={{
                px: 3,
                py: 1.5,
                borderRadius: 2.5,
                color: 'common.white',
                borderColor: 'rgba(255,255,255,0.5)',
                bgcolor: 'rgba(255,255,255,0.08)',
                '&:hover': {
                  borderColor: 'rgba(255,255,255,0.75)',
                  bgcolor: 'rgba(255,255,255,0.14)',
                },
              }}
            >
              {generateMut.isPending ? 'Opening Preview...' : 'Open Reorder Preview'}
            </Button>
            <Button
              variant="contained"
              size="large"
              startIcon={<AddIcon />}
              onClick={() => setWizardOpen(true)}
              sx={{
                px: 4,
                py: 1.5,
                borderRadius: 2.5,
                bgcolor: '#fff7ed',
                color: '#8a3b12',
                boxShadow: '0 18px 36px rgba(92, 36, 8, 0.22)',
                '&:hover': {
                  bgcolor: '#ffffff',
                },
              }}
            >
              New Order
            </Button>
          </Stack>
        </Stack>
      </Paper>

      {/* Tabs */}
      <Tabs
        value={status}
        onChange={(_, v) => {
          setStatus(v);
          setSelectedOrder(null);
        }}
        sx={{ mb: 2 }}
      >
        {statusTabs.map(t => (
          <Tab
            key={t.value}
            value={t.value}
            label={
              <Stack direction="row" alignItems="center" spacing={1}>
                <span>{t.label}</span>
                <Chip size="small" label={orderCountsByStatus[t.value]} sx={{ height: 20 }} />
              </Stack>
            }
          />
        ))}
      </Tabs>

      {/* Order List */}
      <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
        <Paper
          sx={{
            p: 2,
            width: { xs: '100%', md: 360 },
            flexShrink: 0,
            bgcolor: 'background.paper',
            maxHeight: 600,
            overflow: 'auto',
            borderRadius: 3,
          }}
          elevation={0}
        >
          <Stack
            direction={{ xs: 'column', sm: 'row' }}
            justifyContent="space-between"
            alignItems={{ sm: 'flex-start' }}
            spacing={1.5}
            sx={{ mb: 1 }}
          >
            <Box>
              <Typography variant="subtitle1" sx={{ mb: 0.5, fontWeight: 700 }}>
                Order Queues
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {queueHelperText}
              </Typography>
            </Box>
            <Stack direction="row" spacing={1}>
              <Button
                size="small"
                variant={queueGroupMode === 'supplier' ? 'contained' : 'outlined'}
                onClick={() => setQueueGroupMode('supplier')}
              >
                Supplier
              </Button>
              <Button
                size="small"
                variant={queueGroupMode === 'date' ? 'contained' : 'outlined'}
                onClick={() => setQueueGroupMode('date')}
              >
                Date
              </Button>
            </Stack>
          </Stack>
          <Divider sx={{ mb: 1 }} />
          {isLoading ? (
            <Box sx={{ display: 'flex', justifyContent: 'center', py: 4 }}>
              <CircularProgress size={24} />
            </Box>
          ) : ordersError ? (
            <Alert
              severity="error"
              action={
                <Button color="inherit" onClick={() => void reloadOrders()}>
                  Retry
                </Button>
              }
            >
              Unable to load purchase orders.
            </Alert>
          ) : orders.length === 0 ? (
            <Typography variant="body2" color="text.secondary" sx={{ py: 2, textAlign: 'center' }}>
              No {status} orders
            </Typography>
          ) : (
            <Stack spacing={1}>
              {queueSections.map(section => (
                <Box key={section.key}>
                  <Stack
                    direction="row"
                    justifyContent="space-between"
                    alignItems="center"
                    sx={{ mb: 0.75 }}
                  >
                    <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 700 }}>
                      {section.label}
                    </Typography>
                    <Chip
                      size="small"
                      label={`${section.orders.length} order${section.orders.length === 1 ? '' : 's'}`}
                      variant="outlined"
                    />
                  </Stack>
                  <Stack spacing={0.75}>
                    {section.orders.map(po => (
                      <Button
                        key={po.order_id}
                        variant="text"
                        size="small"
                        onClick={() => setSelectedOrder(po)}
                        sx={{
                          justifyContent: 'space-between',
                          alignItems: 'stretch',
                          textAlign: 'left',
                          textTransform: 'none',
                          p: 1.5,
                          borderRadius: 2.5,
                          border: '1px solid',
                          borderColor:
                            selectedOrder?.order_id === po.order_id ? 'primary.main' : 'divider',
                          bgcolor:
                            selectedOrder?.order_id === po.order_id
                              ? 'rgba(198,90,24,0.10)'
                              : 'background.default',
                        }}
                      >
                        <Stack spacing={0.5} sx={{ minWidth: 0 }}>
                          <Typography variant="body2" fontWeight={700}>
                            {po.status === 'cart'
                              ? 'Draft'
                              : po.status === 'pending'
                                ? 'Pending'
                                : 'Delivered'}{' '}
                            #{po.order_id}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {dayjs(po.order_date).format('MMM D, YYYY')} • {po.items.length} line
                            {po.items.length === 1 ? '' : 's'}
                          </Typography>
                        </Stack>
                        <Stack alignItems="flex-end" spacing={0.75}>
                          <Chip
                            size="small"
                            label={
                              po.status === 'cart'
                                ? 'Draft'
                                : po.status === 'pending'
                                  ? 'Awaiting Receipt'
                                  : 'Delivered'
                            }
                            color={
                              po.status === 'pending'
                                ? 'warning'
                                : po.status === 'delivered'
                                  ? 'success'
                                  : 'default'
                            }
                            variant={
                              selectedOrder?.order_id === po.order_id ? 'filled' : 'outlined'
                            }
                          />
                          <Typography variant="body2" fontWeight={700} color="primary.main">
                            ${po.total_order_price.toFixed(2)}
                          </Typography>
                        </Stack>
                      </Button>
                    ))}
                  </Stack>
                </Box>
              ))}
            </Stack>
          )}
        </Paper>

        <Paper
          sx={{
            p: selectedOrder ? 0 : 2,
            flex: 1,
            bgcolor: 'background.paper',
            borderRadius: 3,
            overflow: 'hidden',
            height: { xs: 'auto', md: 720 },
          }}
          elevation={0}
        >
          {selectedOrder ? (
            <Box sx={{ p: 2, height: '100%', minHeight: 0 }}>
              <PurchaseOrderEditor
                key={selectedOrder.order_id}
                order={selectedOrder}
                ingredientNames={ingredientNames}
                actions={purchaseOrders}
                onClose={() => setSelectedOrder(null)}
                onReceive={openReceiptDialog}
              />
            </Box>
          ) : (
            <Box
              sx={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                py: 8,
                color: 'text.secondary',
              }}
            >
              <ShoppingCartIcon sx={{ fontSize: 48, mb: 2, opacity: 0.5 }} />
              <Typography variant="body1" fontWeight={700}>
                Select an order to open its workspace
              </Typography>
              <Typography variant="body2" sx={{ mt: 1, textAlign: 'center', maxWidth: 320 }}>
                Drafts and pending orders open here for review, while delivered orders keep their
                original context for later reference.
              </Typography>
            </Box>
          )}
        </Paper>
      </Stack>

      <Dialog
        open={!!receiptDraft}
        onClose={receiveOrderMut.isPending ? undefined : closeReceiptDialog}
        fullWidth
        maxWidth="md"
      >
        <DialogTitle>Receive Order</DialogTitle>
        <DialogContent dividers>
          {receiptDraft && (
            <Stack spacing={2} sx={{ pt: 1 }}>
              <Stack
                direction={{ xs: 'column', md: 'row' }}
                spacing={1.5}
                justifyContent="space-between"
                alignItems={{ md: 'center' }}
              >
                <TextField
                  label="Actual delivery date"
                  type="date"
                  value={receiptDraft.deliveryDate}
                  onChange={e =>
                    setReceiptDraft(prev =>
                      prev ? { ...prev, deliveryDate: e.target.value } : prev
                    )
                  }
                  InputLabelProps={{ shrink: true }}
                  sx={{ minWidth: { xs: '100%', md: 220 } }}
                />
                <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                  <Chip
                    label={`${receiptDraft.items.length} lines`}
                    size="small"
                    variant="outlined"
                  />
                  <Button variant="text" onClick={resetReceiptDraftToOrdered}>
                    Match All To Ordered
                  </Button>
                </Stack>
              </Stack>

              <Paper variant="outlined" sx={{ overflow: 'hidden' }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Ingredient</TableCell>
                      <TableCell align="right">Ordered</TableCell>
                      <TableCell align="right">Received</TableCell>
                      <TableCell align="right">Variance</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {receiptDraft.items.map(item => {
                      const receivedQty = Number(item.quantity_received || 0);
                      const variance = receivedQty - item.quantity_ordered;

                      return (
                        <TableRow key={item.order_item_id}>
                          <TableCell>
                            <Typography variant="body2" fontWeight={600}>
                              {item.ingredient_name}
                            </Typography>
                            <Typography variant="caption" color="text.secondary">
                              {item.unit}
                            </Typography>
                          </TableCell>
                          <TableCell align="right">{item.quantity_ordered}</TableCell>
                          <TableCell align="right" sx={{ width: 180 }}>
                            <TextField
                              size="small"
                              type="number"
                              value={item.quantity_received}
                              onChange={e =>
                                updateReceiptDraftItem(item.order_item_id, e.target.value)
                              }
                              inputProps={{
                                min: 0,
                                step: '0.01',
                                'aria-label': `Received ${item.ingredient_name}`,
                              }}
                            />
                          </TableCell>
                          <TableCell align="right">
                            <Chip
                              size="small"
                              label={
                                variance === 0
                                  ? 'match'
                                  : variance < 0
                                    ? `${Math.abs(variance)} short`
                                    : `${variance} over`
                              }
                              color={variance === 0 ? 'default' : variance < 0 ? 'warning' : 'info'}
                              variant="outlined"
                            />
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </Paper>
            </Stack>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={closeReceiptDialog} disabled={receiveOrderMut.isPending}>
            Cancel
          </Button>
          <Button
            variant="contained"
            onClick={() => submitReceipt(receiptDraft)}
            disabled={receiveOrderMut.isPending}
          >
            {receiveOrderMut.isPending ? 'Receiving...' : 'Confirm Receipt'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Snackbar */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={4000}
        onClose={() => setSnackbar(s => ({ ...s, open: false }))}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      >
        <Alert
          onClose={() => setSnackbar(s => ({ ...s, open: false }))}
          severity={snackbar.severity}
          variant="filled"
        >
          {snackbar.message}
        </Alert>
      </Snackbar>

      {/* Wizard Dialog */}
      <Dialog
        open={wizardOpen}
        onClose={
          createIngredientOrdersMut.isPending || createFromSuggestionsMut.isPending
            ? undefined
            : closeWizard
        }
        maxWidth="lg"
        fullWidth
        PaperProps={{ sx: { minHeight: 620 } }}
      >
        <DialogTitle sx={{ pb: 1.5 }}>
          <Stack direction="row" alignItems="center" justifyContent="space-between" spacing={2}>
            <Stack direction="row" alignItems="center" spacing={2}>
              <ShoppingCartIcon color="primary" />
              <Box>
                <Typography variant="h6">Build Draft Purchase Order</Typography>
                <Typography variant="body2" color="text.secondary">
                  {wizardDescriptor}
                </Typography>
              </Box>
            </Stack>
            <Stack direction="row" spacing={1} alignItems="center">
              <Chip label={`Step ${wizardStep + 1} of 2`} variant="outlined" />
              {wizardMode && wizardStep === 1 && (
                <Chip
                  color={wizardMode === 'supplier' ? 'primary' : 'secondary'}
                  variant="outlined"
                  label={wizardMode === 'supplier' ? 'Supplier Builder' : 'Ingredient Builder'}
                />
              )}
            </Stack>
          </Stack>
        </DialogTitle>

        <DialogContent
          dividers
          sx={{
            minHeight: 460,
            display: 'flex',
            flexDirection: 'column',
          }}
        >
          <Paper
            variant="outlined"
            sx={{
              p: 1.5,
              mb: 2,
              borderRadius: 2,
              bgcolor: 'background.default',
            }}
          >
            <Stack
              direction={{ xs: 'column', md: 'row' }}
              spacing={1.5}
              justifyContent="space-between"
            >
              <Typography variant="body2" color="text.secondary">
                Save drafts first, then submit them when you are actually ready to place the order.
              </Typography>
              <Stack direction="row" spacing={1} flexWrap="wrap">
                <Chip size="small" label="Draft-first flow" color="primary" variant="outlined" />
                <Chip size="small" label="Review before submit" variant="outlined" />
              </Stack>
            </Stack>
          </Paper>
          {wizardStep === 0 ? (
            renderWizardMainContent()
          ) : (
            <Box
              sx={{
                display: 'grid',
                gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1.55fr) minmax(320px, 0.95fr)' },
                gap: 2,
                flex: 1,
                minHeight: 0,
              }}
            >
              <Box sx={{ minWidth: 0 }}>{renderWizardMainContent()}</Box>
              <Box sx={{ minWidth: 0 }}>{renderBuilderSidebar()}</Box>
            </Box>
          )}
        </DialogContent>

        <DialogActions sx={{ px: 3, py: 2 }}>
          <Button
            onClick={closeWizard}
            disabled={createIngredientOrdersMut.isPending || createFromSuggestionsMut.isPending}
          >
            Close
          </Button>
          <Box sx={{ flex: 1 }} />
          {wizardStep > 0 && (
            <Button startIcon={<ArrowBackIcon />} onClick={handleBack}>
              Change Method
            </Button>
          )}
          {wizardStep === 0 ? (
            <Button variant="contained" onClick={handleNext} disabled={!canProceed()}>
              Continue
            </Button>
          ) : (
            <Button
              variant="contained"
              color="success"
              startIcon={
                createFromSuggestionsMut.isPending || createIngredientOrdersMut.isPending ? (
                  <CircularProgress size={20} color="inherit" />
                ) : (
                  <CheckCircleIcon />
                )
              }
              onClick={handleCreate}
              disabled={
                !canProceed() ||
                createFromSuggestionsMut.isPending ||
                createIngredientOrdersMut.isPending
              }
            >
              {wizardMode === 'supplier'
                ? createFromSuggestionsMut.isPending
                  ? 'Creating...'
                  : `Save ${reviewTotals.supplierCount} Draft(s)`
                : createIngredientOrdersMut.isPending
                  ? 'Creating...'
                  : `Save ${ingredientCartTotals.supplierCount || 1} Draft${ingredientCartTotals.supplierCount === 1 ? '' : 's'}`}
            </Button>
          )}
        </DialogActions>
      </Dialog>
    </Box>
  );
}
