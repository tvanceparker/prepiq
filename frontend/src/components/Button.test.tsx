import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import Button from './Button';

test('uncontrolled toggle retains its state across clicks', () => {
  const onToggle = jest.fn();
  render(<Button toggle onToggle={onToggle} />);
  fireEvent.click(screen.getByRole('button', { name: 'Off' }));
  expect(screen.getByRole('button', { name: 'On' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'On' }));
  expect(onToggle.mock.calls).toEqual([[true], [false]]);
});

test('controlled toggle requests a change without overwriting its supplied state', () => {
  const onToggle = jest.fn();
  render(<Button toggle toggleState={false} onToggle={onToggle} />);
  fireEvent.click(screen.getByRole('button', { name: 'Off' }));
  expect(onToggle).toHaveBeenCalledWith(true);
  expect(screen.getByRole('button', { name: 'Off' })).toBeInTheDocument();
});
