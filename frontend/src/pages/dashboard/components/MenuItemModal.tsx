import React, { useEffect, useId, useState } from 'react';
import { Button, Checkbox, Field, ModalDialog, Notice } from '../../../ui/controls';
import styles from '../../sales/Reports.module.css';
export default function MenuItemModal({ isOpen, onClose, onSubmit, initialData, categories = [] }) {
  const id = useId();
  const [form, setForm] = useState({
    name: '',
    category: '',
    price: '',
    is_active: true,
  });
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  useEffect(() => {
    if (isOpen) {
      setForm({
        name: initialData?.name || '',
        category: initialData?.category || '',
        price: initialData?.price != null ? String(initialData.price) : '',
        is_active: initialData?.is_active ?? true,
      });
      setError('');
    }
  }, [isOpen, initialData]);
  const save = async () => {
    const price = Number(form.price);
    if (
      !form.name.trim() ||
      !form.category.trim() ||
      !form.price.trim() ||
      !Number.isFinite(price) ||
      price < 0
    ) {
      setError('Enter a name, category and valid non-negative price.');
      return;
    }
    setPending(true);
    setError('');
    try {
      await onSubmit({
        ...form,
        price,
      });
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Failed to save menu item.');
    } finally {
      setPending(false);
    }
  };
  return (
    <ModalDialog
      open={isOpen}
      onClose={onClose}
      title={initialData ? 'Edit Menu Item' : 'Add Menu Item'}
      pending={pending}
      actions={
        <>
          <Button onPress={onClose} isDisabled={pending}>
            Cancel
          </Button>
          <Button variant="primary" onPress={save} pending={pending}>
            Save
          </Button>
        </>
      }
    >
      <div className={styles.form}>
        {error && <Notice tone="error">{error}</Notice>}
        <Field
          label="Name"
          required
          value={form.name}
          onChange={event =>
            setForm({
              ...form,
              name: event.target.value,
            })
          }
        />
        <Field
          label="Category"
          required
          list={id}
          value={form.category}
          onChange={event =>
            setForm({
              ...form,
              category: event.target.value,
            })
          }
          help="Choose a category or enter a new one."
        />
        <datalist id={id}>
          {categories.map(category => (
            <option key={String(category)} value={String(category)} />
          ))}
        </datalist>
        <Field
          label="Price"
          type="number"
          required
          min={0}
          step="0.01"
          value={form.price}
          onChange={event =>
            setForm({
              ...form,
              price: event.target.value,
            })
          }
        />
        <Checkbox
          selected={form.is_active}
          onChange={value =>
            setForm({
              ...form,
              is_active: value,
            })
          }
        >
          Active
        </Checkbox>
      </div>
    </ModalDialog>
  );
}
