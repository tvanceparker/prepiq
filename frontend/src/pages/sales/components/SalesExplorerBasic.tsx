import React, { useEffect, useState } from 'react';
import SalesExplorerTable from './SalesExplorerTable';
import { useSalesExplorer } from '../hooks/useSalesExplorer';
import DateSelector from '../../../components/DateSelector';
import { Workspace, WorkspaceHeader, Panel } from '../../../ui/workspace';
import { Button, Field, ComboBoxField, ModalDialog, Notice, Toast } from '../../../ui/controls';
import styles from '../Reports.module.css';
const blankSale = () => ({
  menu_item_id: '',
  sale_timestamp: new Date().toISOString().slice(0, 16),
  quantity_sold: '1',
  sales_channel: '',
});
export default function SalesExplorerBasic() {
  const {
    data,
    menuItems,
    salesChannels,
    loading,
    error,
    filters: { startDate, setStartDate, endDate, setEndDate },
    downloadExcel,
    createSaleRecord,
    updateSaleRecord,
  } = useSalesExplorer();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(blankSale);
  const [pending, setPending] = useState(false);
  const [formError, setFormError] = useState('');
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (!startDate && !endDate) {
      const today = new Date();
      const end = new Date(today);
      end.setDate(end.getDate() - 1);
      const start = new Date(today);
      start.setMonth(start.getMonth() - 1);
      setStartDate(start.toISOString().slice(0, 10));
      setEndDate(end.toISOString().slice(0, 10));
    }
  }, [startDate, endDate, setStartDate, setEndDate]);
  const submit = async () => {
    const qty = Number(form.quantity_sold);
    if (
      !form.menu_item_id ||
      !form.sale_timestamp ||
      !form.sales_channel ||
      !Number.isFinite(qty) ||
      !Number.isInteger(qty) ||
      qty <= 0
    ) {
      setFormError('Choose a menu item, timestamp, channel and positive whole quantity.');
      return;
    }
    setPending(true);
    setFormError('');
    try {
      await createSaleRecord({
        menu_item_id: Number(form.menu_item_id),
        sale_timestamp: new Date(form.sale_timestamp).toISOString(),
        quantity_sold: qty,
        sales_channel: form.sales_channel,
        revenue: 0,
      });
      setOpen(false);
      setForm(blankSale());
      setSaved(true);
    } catch (failure) {
      setFormError(failure instanceof Error ? failure.message : 'Failed to create sale.');
    } finally {
      setPending(false);
    }
  };
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Sales review"
        title="Sales Explorer"
        description="Inspect sales records and make controlled manual corrections."
        actions={
          <>
            <Button
              onPress={() => {
                setFormError('');
                setOpen(true);
              }}
              variant="primary"
            >
              Create New Sale
            </Button>
            <Button onPress={downloadExcel} isDisabled={!startDate || !endDate}>
              Download Excel
            </Button>
          </>
        }
      />
      <Panel>
        <DateSelector
          label="Select Date Range"
          startDate={startDate ? new Date(startDate) : null}
          endDate={endDate ? new Date(endDate) : null}
          onStartDateChange={date => setStartDate(date.toISOString().slice(0, 10))}
          onEndDateChange={date => setEndDate(date.toISOString().slice(0, 10))}
          mode="range"
          direction="backward"
        />
      </Panel>
      {error && <Notice tone="error">{String(error)}</Notice>}
      <SalesExplorerTable
        data={data}
        loading={loading}
        updateSaleRecord={updateSaleRecord}
        salesChannels={salesChannels}
      />
      <ModalDialog
        open={open}
        onClose={() => setOpen(false)}
        title="Create New Sale"
        pending={pending}
        actions={
          <>
            <Button onPress={() => setOpen(false)} isDisabled={pending}>
              Cancel
            </Button>
            <Button variant="primary" onPress={submit} pending={pending}>
              Create
            </Button>
          </>
        }
      >
        <div className={styles.form}>
          {formError && <Notice tone="error">{formError}</Notice>}
          <ComboBoxField
            label="Menu Item"
            value={form.menu_item_id || null}
            onChange={value =>
              setForm({
                ...form,
                menu_item_id: value || '',
              })
            }
            options={menuItems.map(item => ({
              id: String(item.menu_item_id),
              label: item.name || item.menu_item_name,
            }))}
          />
          <Field
            label="Sale Timestamp"
            type="datetime-local"
            required
            value={form.sale_timestamp}
            onChange={event =>
              setForm({
                ...form,
                sale_timestamp: event.target.value,
              })
            }
          />
          <Field
            label="Quantity Sold"
            type="number"
            required
            min={1}
            step={1}
            value={form.quantity_sold}
            onChange={event =>
              setForm({
                ...form,
                quantity_sold: event.target.value,
              })
            }
          />
          <ComboBoxField
            label="Sales Channel"
            value={form.sales_channel || null}
            onChange={value =>
              setForm({
                ...form,
                sales_channel: value || '',
              })
            }
            options={salesChannels.map(value => ({
              id: value,
              label: value,
            }))}
          />
        </div>
      </ModalDialog>
      {saved && (
        <Toast message="Sale created successfully" tone="success" onClose={() => setSaved(false)} />
      )}
    </Workspace>
  );
}
