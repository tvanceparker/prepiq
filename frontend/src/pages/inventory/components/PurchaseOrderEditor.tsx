import { useState } from 'react';
import {
  Box,
  Paper,
  Stack,
  Typography,
  Button,
  IconButton,
  TextField,
  Autocomplete,
  Table,
  TableHead,
  TableRow,
  TableCell,
  TableBody,
  Alert,
  Chip,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import DeleteIcon from '@mui/icons-material/Delete';
import CheckIcon from '@mui/icons-material/Check';
import CloseIcon from '@mui/icons-material/Close';
import RemoveIcon from '@mui/icons-material/Remove';
import dayjs from 'dayjs';
import type {
  PurchaseOrder,
  PurchaseOrderItem,
  IngredientName,
} from '../../../interfaces/inventory';
import type { PurchaseOrdersActions } from '../hooks/usePurchaseOrders';
import {
  getOrderSourceLabel,
  getExplanationEmptyState,
  getReviewItemWarnings,
  formatExplanationValue,
  formatSelectionRule,
} from './purchaseOrderPresentation';

interface PurchaseOrderEditorProps {
  order: PurchaseOrder;
  ingredientNames: IngredientName[];
  actions: Pick<
    PurchaseOrdersActions,
    | 'addItemMut'
    | 'updateItemMut'
    | 'removeItemMut'
    | 'deleteOrderMut'
    | 'updateStatusMut'
    | 'showToast'
  >;
  onClose: () => void;
  onReceive: (order: PurchaseOrder) => void;
}

/** Stable component identity keeps line forms intact when queries or notifications update. */
export default function PurchaseOrderEditor({
  order,
  ingredientNames,
  actions,
  onClose,
  onReceive,
}: PurchaseOrderEditorProps) {
  const { addItemMut, updateItemMut, removeItemMut, deleteOrderMut, updateStatusMut, showToast } =
    actions;
  const [confirmDeleteDraft, setConfirmDeleteDraft] = useState(false);
  const [selIngredient, setSelIngredient] = useState<IngredientName | null>(null);
  const [qty, setQty] = useState('');
  const [unit, setUnit] = useState('unit');
  const [price, setPrice] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editQty, setEditQty] = useState('');

  const addItem = () => {
    if (
      !selIngredient ||
      !Number.isFinite(Number(qty)) ||
      Number(qty) <= 0 ||
      !price.trim() ||
      !Number.isFinite(Number(price)) ||
      Number(price) < 0 ||
      !unit.trim()
    ) {
      showToast('Fill ingredient, quantity and price.', 'warning');
      return;
    }
    addItemMut.mutate(
      {
        order_id: order.order_id,
        item: {
          ingredient_id: selIngredient.ingredient_id,
          quantity_ordered: Number(qty),
          unit: unit.trim(),
          unit_price: Number(price),
        },
      },
      {
        onSuccess: () => {
          setSelIngredient(null);
          setQty('');
          setPrice('');
        },
      }
    );
  };

  const beginEdit = (item: PurchaseOrderItem) => {
    if (order.status !== 'cart') return;
    setEditingId(item.order_item_id);
    setEditQty(item.quantity_ordered.toString());
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditQty('');
  };

  const saveEdit = () => {
    if (editingId === null) return;
    const qtyVal = Number(editQty);
    if (!Number.isFinite(qtyVal) || qtyVal <= 0) {
      showToast('Enter a valid quantity.', 'warning');
      return;
    }
    updateItemMut.mutate(
      {
        order_id: order.order_id,
        order_item_id: editingId,
        updates: {
          quantity_ordered: qtyVal,
        },
      },
      {
        onSuccess: () => {
          cancelEdit();
        },
      }
    );
  };

  const total = (order.items || []).reduce((s, it) => s + (Number(it.total_item_price) || 0), 0);
  const reviewItems = order.review_context?.explanation_items || [];
  const sourceLabel = getOrderSourceLabel(order.review_context?.source_type);
  const workspaceScrollSx = {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    pr: { md: 0.5 },
    mr: { md: -0.5 },
  };
  const nudgeDraftItemQuantity = (item: PurchaseOrderItem, delta: number) => {
    const nextQty = Math.max(1, Number(item.quantity_ordered) + delta);
    updateItemMut.mutate({
      order_id: order.order_id,
      order_item_id: item.order_item_id,
      updates: {
        quantity_ordered: nextQty,
      },
    });
  };

  const explanationSection = (
    <Box>
      <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1.25 }}>
        Why This Order Exists
      </Typography>
      {reviewItems.length > 0 ? (
        <Stack spacing={1.5}>
          {reviewItems.map(item => {
            const explanation = item.explanation;
            const warnings = getReviewItemWarnings(explanation);
            return (
              <Paper
                key={`${item.supplier_id}-${item.ingredient_id}`}
                variant="outlined"
                sx={{ p: 2 }}
              >
                <Stack spacing={0.75}>
                  <Stack
                    direction={{ xs: 'column', md: 'row' }}
                    justifyContent="space-between"
                    spacing={1}
                  >
                    <Box>
                      <Typography variant="body1" fontWeight={600}>
                        {item.ingredient_name}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {item.quantity_to_order ?? 0} {item.unit || ''}
                        {item.packs_to_order ? ` • ${item.packs_to_order} packs` : ''}
                      </Typography>
                    </Box>
                    {typeof item.line_total === 'number' && (
                      <Typography variant="subtitle2" fontWeight={700} color="primary.main">
                        ${item.line_total.toFixed(2)}
                      </Typography>
                    )}
                  </Stack>
                  {explanation?.summary && (
                    <Typography variant="body2" color="text.secondary">
                      {explanation.summary}
                    </Typography>
                  )}
                  {explanation && (
                    <Box sx={{ p: 1.5, borderRadius: 1.5, bgcolor: 'background.default' }}>
                      <Typography variant="caption" color="text.secondary" display="block">
                        Stock {formatExplanationValue(explanation.why_reorder.current_stock)}{' '}
                        {explanation.why_reorder.current_unit} vs reorder point{' '}
                        {formatExplanationValue(explanation.why_reorder.reorder_point)}.
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block">
                        Lead {formatExplanationValue(explanation.why_reorder.lead_demand)} + shelf{' '}
                        {formatExplanationValue(explanation.why_reorder.shelf_demand)} + safety{' '}
                        {formatExplanationValue(explanation.why_reorder.safety_stock)} = target{' '}
                        {formatExplanationValue(explanation.why_reorder.reorder_target)}.
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block">
                        ABC {explanation.policy_factors.abc_class} x{' '}
                        {formatExplanationValue(explanation.policy_factors.abc_multiplier)}; MOQ
                        floor {formatExplanationValue(explanation.policy_factors.moq_floor)}; final
                        before packs{' '}
                        {formatExplanationValue(
                          explanation.quantity_factors.final_quantity_before_pack_rounding
                        )}
                        .
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block">
                        {formatExplanationValue(explanation.quantity_factors.packs_to_order)} packs
                        x {formatExplanationValue(explanation.quantity_factors.quantity_per_pack)}{' '}
                        {explanation.quantity_factors.supplier_unit} ={' '}
                        {formatExplanationValue(
                          explanation.quantity_factors.total_quantity_ordered
                        )}{' '}
                        {explanation.quantity_factors.supplier_unit}.
                      </Typography>
                      <Typography variant="caption" color="text.secondary" display="block">
                        Supplier: {explanation.supplier_factors.selected_supplier} (
                        {formatSelectionRule(explanation.supplier_factors.selection_rule)}).
                      </Typography>
                      {warnings.length > 0 && (
                        <Typography
                          variant="caption"
                          color="warning.main"
                          display="block"
                          sx={{ mt: 0.5 }}
                        >
                          Assumptions: {warnings.join(', ')}.
                        </Typography>
                      )}
                    </Box>
                  )}
                </Stack>
              </Paper>
            );
          })}
        </Stack>
      ) : (
        <Paper variant="outlined" sx={{ p: 2, bgcolor: 'background.default' }}>
          <Typography variant="body2" color="text.secondary">
            {getExplanationEmptyState(order.review_context?.source_type)}
          </Typography>
        </Paper>
      )}
    </Box>
  );

  const itemsTable = (
    <Table size="small">
      <TableHead>
        <TableRow>
          <TableCell>Ingredient</TableCell>
          <TableCell align="right">Qty</TableCell>
          <TableCell align="right">Received</TableCell>
          <TableCell>Unit</TableCell>
          <TableCell align="right">Unit Price</TableCell>
          <TableCell align="right">Line Total</TableCell>
          <TableCell align="center">Actions</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {(order.items || []).map(it => {
          const isEditing = editingId === it.order_item_id;
          const qtyVal = isEditing ? editQty : it.quantity_ordered.toString();
          const lineTotal = Number(qtyVal || 0) * Number(it.unit_price || 0);

          return (
            <TableRow
              key={it.order_item_id}
              hover={order.status === 'cart'}
              onClick={() => beginEdit(it)}
              sx={{ cursor: order.status === 'cart' ? 'pointer' : 'default' }}
              selected={isEditing}
            >
              <TableCell>{it.ingredient_name}</TableCell>
              <TableCell align="right" sx={{ width: 120 }}>
                {isEditing ? (
                  <TextField
                    size="small"
                    type="number"
                    value={qtyVal}
                    onChange={e => setEditQty(e.target.value)}
                    inputProps={{ min: 0, step: '0.01' }}
                  />
                ) : (
                  it.quantity_ordered
                )}
              </TableCell>
              <TableCell align="right" sx={{ width: 120 }}>
                {it.quantity_received !== null && it.quantity_received !== undefined ? (
                  <Typography
                    color={
                      it.variance_status === 'short'
                        ? 'warning.main'
                        : it.variance_status === 'over'
                          ? 'info.main'
                          : 'text.primary'
                    }
                    fontWeight={it.variance_status && it.variance_status !== 'matched' ? 700 : 400}
                  >
                    {it.quantity_received}
                  </Typography>
                ) : (
                  '—'
                )}
              </TableCell>
              <TableCell sx={{ width: 120 }}>{it.unit}</TableCell>
              <TableCell align="right" sx={{ width: 140 }}>
                {`$${Number(it.unit_price).toFixed(2)}`}
              </TableCell>
              <TableCell align="right">${lineTotal.toFixed(2)}</TableCell>
              <TableCell align="center">
                {isEditing ? (
                  <Stack direction="row" spacing={0.5} justifyContent="center">
                    <IconButton
                      size="small"
                      color="success"
                      onClick={e => {
                        e.stopPropagation();
                        saveEdit();
                      }}
                      disabled={updateItemMut.isPending}
                    >
                      <CheckIcon fontSize="small" />
                    </IconButton>
                    <IconButton
                      size="small"
                      color="inherit"
                      onClick={e => {
                        e.stopPropagation();
                        cancelEdit();
                      }}
                      disabled={updateItemMut.isPending}
                    >
                      <CloseIcon fontSize="small" />
                    </IconButton>
                  </Stack>
                ) : (
                  <IconButton
                    color="error"
                    size="small"
                    onClick={e => {
                      e.stopPropagation();
                      removeItemMut.mutate({
                        order_id: order.order_id,
                        order_item_id: it.order_item_id,
                      });
                    }}
                    disabled={order.status !== 'cart'}
                  >
                    <DeleteIcon />
                  </IconButton>
                )}
              </TableCell>
            </TableRow>
          );
        })}
        <TableRow>
          <TableCell colSpan={5} align="right" sx={{ fontWeight: 600, borderBottom: 'none' }}>
            Total
          </TableCell>
          <TableCell align="right" sx={{ fontWeight: 600, borderBottom: 'none' }}>
            ${total.toFixed(2)}
          </TableCell>
          <TableCell sx={{ borderBottom: 'none' }} />
        </TableRow>
      </TableBody>
    </Table>
  );

  return (
    <Stack spacing={2.5} sx={{ height: '100%', minHeight: 0 }}>
      <Stack direction={{ xs: 'column', md: 'row' }} justifyContent="space-between" spacing={2}>
        <Box>
          <Typography variant="h6">Order #{order.order_id}</Typography>
          <Typography variant="body2" color="text.secondary">
            {order.supplier_name}
          </Typography>
        </Box>
        <Stack direction="row" spacing={1} flexWrap="wrap">
          <Chip
            label={order.status.toUpperCase()}
            color={order.status === 'pending' ? 'warning' : 'default'}
          />
          <Chip label={sourceLabel} variant="outlined" color="primary" />
          {order.review_context?.source_run_date && (
            <Chip
              label={`Run ${dayjs(order.review_context.source_run_date).format('MMM D')}`}
              variant="outlined"
            />
          )}
        </Stack>
      </Stack>

      {order.expected_delivery_stale && order.expected_delivery_status_message && (
        <Alert severity="warning">{order.expected_delivery_status_message}</Alert>
      )}

      <Stack direction={{ xs: 'column', md: 'row' }} spacing={1.5}>
        <Paper variant="outlined" sx={{ p: 1.5, flex: 1, bgcolor: 'background.default' }}>
          <Typography variant="caption" color="text.secondary">
            Order Date
          </Typography>
          <Typography variant="subtitle1" fontWeight={700}>
            {dayjs(order.order_date).format('MMM D, YYYY')}
          </Typography>
        </Paper>
        <Paper variant="outlined" sx={{ p: 1.5, flex: 1, bgcolor: 'background.default' }}>
          <Typography variant="caption" color="text.secondary">
            Expected Delivery
          </Typography>
          <Typography variant="subtitle1" fontWeight={700}>
            {order.expected_delivery_date
              ? dayjs(order.expected_delivery_date).format('MMM D, YYYY')
              : '-'}
          </Typography>
        </Paper>
        <Paper variant="outlined" sx={{ p: 1.5, flex: 1, bgcolor: 'background.default' }}>
          <Typography variant="caption" color="text.secondary">
            Items
          </Typography>
          <Typography variant="subtitle1" fontWeight={700}>
            {order.items.length}
          </Typography>
        </Paper>
        <Paper variant="outlined" sx={{ p: 1.5, flex: 1, bgcolor: 'background.default' }}>
          <Typography variant="caption" color="text.secondary">
            Total
          </Typography>
          <Typography variant="subtitle1" fontWeight={700} color="primary.main">
            ${total.toFixed(2)}
          </Typography>
        </Paper>
      </Stack>

      {order.notes && (
        <Paper variant="outlined" sx={{ p: 2, bgcolor: 'background.default' }}>
          <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 0.5 }}>
            Notes
          </Typography>
          <Typography variant="body2">{order.notes}</Typography>
        </Paper>
      )}

      {order.status === 'cart' ? (
        <Box sx={workspaceScrollSx}>
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', lg: 'minmax(0, 1.45fr) minmax(320px, 0.95fr)' },
              gap: 2,
              alignItems: 'start',
              pb: 0.5,
            }}
          >
            <Stack spacing={2} sx={{ minWidth: 0 }}>
              <Paper variant="outlined" sx={{ p: 2.5 }}>
                <Stack spacing={2}>
                  <Box>
                    <Typography variant="subtitle1" fontWeight={700}>
                      Edit Draft Lines
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                      Keep working in the same draft-style workspace before you submit the order.
                    </Typography>
                  </Box>
                  <Stack direction="row" alignItems="center" spacing={1} sx={{ flexWrap: 'wrap' }}>
                    <Autocomplete
                      options={ingredientNames}
                      getOptionLabel={opt => opt.ingredient_name}
                      value={selIngredient}
                      onChange={(_, v) => setSelIngredient(v)}
                      renderInput={params => (
                        <TextField {...params} label="Ingredient" size="small" />
                      )}
                      sx={{ minWidth: 240 }}
                    />
                    <TextField
                      size="small"
                      label="Qty"
                      value={qty}
                      onChange={e => setQty(e.target.value)}
                      sx={{ width: 100 }}
                    />
                    <TextField
                      size="small"
                      label="Unit"
                      value={unit}
                      onChange={e => setUnit(e.target.value)}
                      sx={{ width: 120 }}
                    />
                    <TextField
                      size="small"
                      label="Unit Price"
                      value={price}
                      onChange={e => setPrice(e.target.value)}
                      sx={{ width: 140 }}
                    />
                    <Button
                      variant="contained"
                      startIcon={<AddIcon />}
                      onClick={addItem}
                      disabled={addItemMut.isPending}
                    >
                      Add Item
                    </Button>
                  </Stack>
                </Stack>
              </Paper>

              {explanationSection}

              <Paper variant="outlined" sx={{ p: 1.5, overflow: 'hidden' }}>
                {itemsTable}
              </Paper>
            </Stack>

            <Paper
              variant="outlined"
              sx={{
                p: 2.5,
                height: 'fit-content',
                bgcolor: 'background.paper',
              }}
            >
              <Stack spacing={1.5} sx={{ mb: 2 }}>
                <Box>
                  <Typography variant="subtitle1" fontWeight={700}>
                    Current Draft
                  </Typography>
                  <Typography variant="body2" color="text.secondary">
                    Adjust quantities here, then submit once the draft looks right. Scratch drafts
                    can be deleted in one step.
                  </Typography>
                </Box>
                <Stack direction="row" spacing={1}>
                  <Paper
                    variant="outlined"
                    sx={{ p: 1.25, flex: 1, bgcolor: 'background.default' }}
                  >
                    <Typography variant="caption" color="text.secondary">
                      Items
                    </Typography>
                    <Typography variant="h6" fontWeight={700}>
                      {order.items.length}
                    </Typography>
                  </Paper>
                  <Paper
                    variant="outlined"
                    sx={{ p: 1.25, flex: 1, bgcolor: 'background.default' }}
                  >
                    <Typography variant="caption" color="text.secondary">
                      Total
                    </Typography>
                    <Typography variant="h6" fontWeight={700} color="primary.main">
                      ${total.toFixed(2)}
                    </Typography>
                  </Paper>
                </Stack>
              </Stack>

              {confirmDeleteDraft && (
                <Alert
                  severity="warning"
                  sx={{ mb: 2 }}
                  action={
                    <Button
                      color="inherit"
                      size="small"
                      onClick={() => setConfirmDeleteDraft(false)}
                    >
                      Keep Draft
                    </Button>
                  }
                >
                  Deleting this draft removes every line item in the order. Use this when the draft
                  was only temporary or built by mistake.
                </Alert>
              )}

              <Stack spacing={1.25}>
                {order.items.length === 0 ? (
                  <Paper
                    variant="outlined"
                    sx={{
                      p: 2.5,
                      textAlign: 'center',
                      bgcolor: 'background.default',
                      color: 'text.secondary',
                    }}
                  >
                    <Typography variant="subtitle2" fontWeight={700} sx={{ mb: 0.5 }}>
                      No lines in this draft yet
                    </Typography>
                    <Typography variant="body2">
                      Add ingredients on the left and they will stay anchored here while you build.
                    </Typography>
                    <Button
                      variant="outlined"
                      color="error"
                      startIcon={<DeleteIcon />}
                      sx={{ mt: 1.5 }}
                      onClick={() => setConfirmDeleteDraft(true)}
                    >
                      Delete Empty Draft
                    </Button>
                  </Paper>
                ) : (
                  order.items.map(item => (
                    <Paper
                      key={item.order_item_id}
                      variant="outlined"
                      sx={{ p: 1.5, bgcolor: 'background.default' }}
                    >
                      <Stack direction="row" spacing={1} alignItems="center">
                        <Box sx={{ flex: 1 }}>
                          <Typography variant="body2" fontWeight={600}>
                            {item.ingredient_name}
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            ${Number(item.unit_price).toFixed(2)} per {item.unit}
                          </Typography>
                        </Box>
                        <Stack direction="row" spacing={0.25} alignItems="center">
                          <IconButton
                            size="small"
                            onClick={() => nudgeDraftItemQuantity(item, -1)}
                            disabled={updateItemMut.isPending}
                          >
                            <RemoveIcon fontSize="small" />
                          </IconButton>
                          <Typography sx={{ minWidth: 34, textAlign: 'center' }}>
                            {item.quantity_ordered}
                          </Typography>
                          <IconButton
                            size="small"
                            onClick={() => nudgeDraftItemQuantity(item, 1)}
                            disabled={updateItemMut.isPending}
                          >
                            <AddIcon fontSize="small" />
                          </IconButton>
                        </Stack>
                        <Typography variant="body2" sx={{ minWidth: 82, textAlign: 'right' }}>
                          ${Number(item.total_item_price || 0).toFixed(2)}
                        </Typography>
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() =>
                            removeItemMut.mutate({
                              order_id: order.order_id,
                              order_item_id: item.order_item_id,
                            })
                          }
                          disabled={removeItemMut.isPending}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </Stack>
                    </Paper>
                  ))
                )}
              </Stack>

              <Stack direction="row" spacing={1} sx={{ mt: 2.5 }}>
                <Button
                  variant="contained"
                  disabled={updateStatusMut.isPending}
                  onClick={() =>
                    updateStatusMut.mutate({ order_id: order.order_id, status: 'pending' })
                  }
                >
                  {updateStatusMut.isPending ? 'Submitting...' : 'Submit Draft'}
                </Button>
                <Button
                  variant={confirmDeleteDraft ? 'contained' : 'outlined'}
                  color="error"
                  startIcon={<DeleteIcon />}
                  onClick={() => {
                    if (!confirmDeleteDraft) {
                      setConfirmDeleteDraft(true);
                      return;
                    }
                    deleteOrderMut.mutate(order.order_id);
                  }}
                  disabled={deleteOrderMut.isPending}
                >
                  {deleteOrderMut.isPending
                    ? 'Deleting...'
                    : confirmDeleteDraft
                      ? 'Confirm Delete Draft'
                      : 'Delete Draft'}
                </Button>
                <Button variant="text" color="inherit" onClick={() => onClose()}>
                  Close
                </Button>
              </Stack>
            </Paper>
          </Box>
        </Box>
      ) : (
        <Box sx={workspaceScrollSx}>
          <Stack spacing={2.5} sx={{ pb: 0.5 }}>
            {explanationSection}

            {itemsTable}

            <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
              {order.status === 'pending' && (
                <Button variant="outlined" onClick={() => onReceive(order)}>
                  Receive Order
                </Button>
              )}
              {order.status !== 'delivered' && (
                <Button variant="text" color="inherit" onClick={() => onClose()}>
                  Close
                </Button>
              )}
            </Stack>
          </Stack>
        </Box>
      )}
    </Stack>
  );
}
