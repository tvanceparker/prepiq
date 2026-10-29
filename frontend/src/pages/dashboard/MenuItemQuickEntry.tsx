import React, { useMemo, useState } from 'react';
import { useDashboardForm } from './hooks/useDashboardForm';
import MenuItemTable from './components/MenuItemTable';
import FilterButtons from '../../components/FilterButtons';
import { Workspace, WorkspaceHeader, Panel } from '../../ui/workspace';
import { Button, Notice, Toast, type FeedbackTone } from '../../ui/controls';
export default function MenuItemQuickEntry() {
  const { menuItems, loading, error, addItem, editItem, retry } = useDashboardForm();
  const [categories, setCategories] = useState<Array<string | number>>([]);
  const [status, setStatus] = useState<Array<string | number>>(['active']);
  const [notification, setNotification] = useState<{
    message: string;
    tone: FeedbackTone;
  } | null>(null);
  const categoryItems = useMemo(
    () =>
      Array.from(new Set(menuItems.map(item => item.category).filter(Boolean))).map(category => ({
        id: category,
        name: category,
      })),
    [menuItems]
  );
  const filtered = menuItems.filter(
    item =>
      (!categories.length || categories.includes(item.category)) &&
      (!status.length || status.includes(item.is_active ? 'active' : 'inactive'))
  );
  return (
    <Workspace>
      <WorkspaceHeader
        title="Menu Item Quick Entry"
        description="Create menu items, update prices and manage availability."
      />
      <Panel title="Filter menu items">
        <FilterButtons
          items={categoryItems}
          selectedItems={categories}
          setSelectedItems={setCategories}
          label="Filter by Category"
          allLabel="All Categories"
        />
        <FilterButtons
          items={[
            {
              id: 'active',
              name: 'Active',
            },
            {
              id: 'inactive',
              name: 'Inactive',
            },
          ]}
          selectedItems={status}
          setSelectedItems={setStatus}
          label="Filter by Status"
        />
      </Panel>
      {error && (
        <Notice tone="error">
          {error.message}{' '}
          <Button
            onPress={() => {
              void retry();
            }}
          >
            Retry
          </Button>
        </Notice>
      )}
      <MenuItemTable
        menuItems={filtered}
        loading={loading}
        handleUpdateMenuItem={editItem}
        handleAddMenuItem={addItem}
        showSnackbar={(message: string, tone: FeedbackTone = 'success') =>
          setNotification({
            message,
            tone,
          })
        }
      />
      {notification && (
        <Toast
          message={notification.message}
          tone={notification.tone}
          onClose={() => setNotification(null)}
        />
      )}
    </Workspace>
  );
}
