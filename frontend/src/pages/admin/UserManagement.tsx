import { useMemo, useState } from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { useEmployees } from './hooks/useEmployees';
import EmployeeDialog from './components/UserManagementBasicModal';
import type { Employee, EmployeeWrite } from '../../interfaces/admin';
import { Workspace, WorkspaceHeader, Panel, Stat, workspaceStyles as s } from '../../ui/workspace';
import { Button, ModalDialog, Notice } from '../../ui/controls';
import { DataTable } from '../../ui/DataTable';
import { getErrorMessage } from '../../utils/errors';
export default function UserManagement() {
  const h = useEmployees();
  const [editing, setEditing] = useState<Employee | 'new' | null>(null);
  const [disabling, setDisabling] = useState<Employee | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState('');
  const [status, setStatus] = useState<'active' | 'inactive'>('active');
  const [success, setSuccess] = useState('');
  const roleName = (employee: Employee) =>
    h.roles.find(role => role.role_id === employee.role_id)?.name || 'Unassigned';
  const columns: ColumnDef<Employee, any>[] = [
    { accessorKey: 'name', header: 'Name' },
    { accessorKey: 'username', header: 'Username' },
    { accessorKey: 'email', header: 'Email' },
    { accessorKey: 'phone', header: 'Phone' },
    { id: 'role', accessorFn: roleName, header: 'Role' },
    { accessorKey: 'pay_rate', header: 'Pay rate' },
    { accessorKey: 'employment_type', header: 'Employment' },
    {
      id: 'actions',
      header: 'Actions',
      enableSorting: false,
      cell: ({ row }) => (
        <div className={s.actions}>
          <Button
            size="small"
            isDisabled={roleName(row.original) === 'Admin'}
            onPress={() => setEditing(row.original)}
          >
            Edit {row.original.name}
          </Button>
          {row.original.is_active && (
            <Button
              size="small"
              variant="danger"
              isDisabled={roleName(row.original) === 'Admin'}
              onPress={() => {
                setFailure('');
                setDisabling(row.original);
              }}
            >
              Disable {row.original.name}
            </Button>
          )}
        </div>
      ),
    },
  ];
  const filtered = useMemo(
    () =>
      h.employees.filter(employee =>
        status === 'active' ? employee.is_active : !employee.is_active
      ),
    [h.employees, status]
  );
  const save = async (data: EmployeeWrite) => {
    if (editing && editing !== 'new') await h.editEmployee(editing.employee_id, data);
    else await h.addEmployee(data);
    setSuccess('Employee saved.');
    setEditing(null);
  };
  const disable = async () => {
    if (!disabling) return;
    setBusy(true);
    setFailure('');
    try {
      await h.removeEmployee(disabling.employee_id);
      setSuccess('Employee disabled.');
      setDisabling(null);
    } catch (err) {
      setFailure(getErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Workspace>
      <WorkspaceHeader
        title="User Management"
        eyebrow="Administration"
        description="Manage staff accounts and access."
        actions={
          <Button
            variant="primary"
            isDisabled={h.loading || !!h.error}
            onPress={() => setEditing('new')}
          >
            Add employee
          </Button>
        }
      />
      <div className={s.stats}>
        <Stat label="Active employees" value={h.employees.filter(e => e.is_active).length} />
        <Stat
          label="Active admins"
          value={h.employees.filter(e => e.is_active && roleName(e) === 'Admin').length}
        />
        <Stat label="Inactive accounts" value={h.employees.filter(e => !e.is_active).length} />
      </div>
      {success && <Notice tone="success">{success}</Notice>}
      {h.error && (
        <Notice tone="error">
          Unable to load staff accounts. <Button onPress={h.retry}>Retry</Button>
        </Notice>
      )}
      <Panel title="Staff accounts">
        <div role="group" aria-label="Employee status" className={s.actions}>
          {(['active', 'inactive'] as const).map(value => (
            <Button key={value} aria-pressed={status === value} onPress={() => setStatus(value)}>
              {value === 'active' ? 'Active' : 'Inactive'}
            </Button>
          ))}
        </div>
        {h.loading && <Notice>Loading employees…</Notice>}
        <DataTable
          label="Employees"
          data={filtered}
          columns={columns}
          getRowId={row => String(row.employee_id)}
          emptyMessage="No employees found"
        />
      </Panel>
      {editing && (
        <EmployeeDialog
          employee={editing === 'new' ? null : editing}
          roles={h.roles}
          onClose={() => setEditing(null)}
          onSave={save}
        />
      )}
      <ModalDialog
        open={!!disabling}
        onClose={() => setDisabling(null)}
        title="Disable employee"
        pending={busy}
        actions={
          <>
            <Button isDisabled={busy} onPress={() => setDisabling(null)}>
              Cancel
            </Button>
            <Button variant="danger" pending={busy} onPress={() => void disable()}>
              Disable employee
            </Button>
          </>
        }
      >
        <p>Disable access for {disabling?.name}? Their historical records will remain available.</p>
        {failure && <Notice tone="error">{failure}</Notice>}
      </ModalDialog>
    </Workspace>
  );
}
