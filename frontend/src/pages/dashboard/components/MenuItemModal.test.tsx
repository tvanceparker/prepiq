import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom';
import MenuItemModal from './MenuItemModal';

it('keeps valid free-text categories, entered price and an API failure inside the active editor', async () => {
  const submit = jest.fn().mockRejectedValue(new Error('Menu is locked. Retry later.'));
  render(
    <MenuItemModal
      isOpen
      onClose={jest.fn()}
      onSubmit={submit}
      initialData={{ name: 'Burger', category: 'Main', price: 15, is_active: true }}
      categories={['Main']}
    />
  );
  const modal = screen.getByRole('dialog', { name: 'Edit Menu Item' });
  fireEvent.change(within(modal).getByLabelText('Category'), { target: { value: 'Seasonal' } });
  fireEvent.change(within(modal).getByLabelText('Price'), { target: { value: '18.50' } });
  fireEvent.click(within(modal).getByRole('button', { name: 'Save' }));
  expect(await within(modal).findByRole('alert')).toHaveTextContent('Menu is locked. Retry later.');
  expect(within(modal).getByLabelText('Category')).toHaveValue('Seasonal');
  expect(within(modal).getByLabelText('Price')).toHaveValue(18.5);
  expect(submit).toHaveBeenCalledWith({
    name: 'Burger',
    category: 'Seasonal',
    price: 18.5,
    is_active: true,
  });
});
