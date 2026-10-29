import { useEffect, useMemo, useRef, useState } from 'react';
import { LayoutAnimation, Platform, ScrollView, UIManager, View } from 'react-native';
import type { Employee } from '../../../interfaces/admin';
import {
  ActivityIndicator,
  Badge,
  Button,
  Card,
  Chip,
  Dialog,
  Divider,
  IconButton,
  Portal,
  Searchbar,
  Snackbar,
  Text,
  useTheme,
} from '../../../ui';
import { adminErrorMessage } from '../employeeForm';
import { useEmployees } from '../hooks/useEmployees';
import EmployeeDialog from './EmployeeDialog';
export default function UserManagementBasic() {
  const theme = useTheme();
  const {
    employees,
    roles,
    loading,
    error,
    addEmployee,
    editEmployee,
    removeEmployee,
    fetchEmployees,
  } = useEmployees();
  const [statusFilter, setStatusFilter] = useState<'active' | 'inactive'>('active');
  const [roleFilter, setRoleFilter] = useState<number | 'all'>('all');
  const [search, setSearch] = useState('');
  const [snack, setSnack] = useState<{
    visible: boolean;
    message: string;
  }>({
    visible: false,
    message: '',
  });
  const [editOpen, setEditOpen] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const [deactivating, setDeactivating] = useState(false);
  const [deactivateError, setDeactivateError] = useState('');
  const deactivateBusy = useRef(false);
  const closeDeactivate = () => {
    if (!deactivateBusy.current) setConfirmId(null);
  };
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const rows = useMemo(() => {
    const q = search.toLowerCase();
    return employees
      .filter(e => (statusFilter === 'active' ? e.is_active : !e.is_active))
      .filter(e => (roleFilter === 'all' ? true : e.role_id === roleFilter))
      .filter(e => !q || e.name.toLowerCase().includes(q) || e.email.toLowerCase().includes(q))
      .map(e => ({ ...e, roleName: roles.find(r => r.role_id === e.role_id)?.name }));
  }, [employees, roles, statusFilter, roleFilter, search]);
  useEffect(() => {
    if (Platform.OS === 'android' && UIManager.setLayoutAnimationEnabledExperimental) {
      UIManager.setLayoutAnimationEnabledExperimental(true);
    }
  }, []);
  const onAdd = () => {
    setEditingEmployee(null);
    setEditOpen(true);
  };
  const onEdit = (id: number) => {
    const employee = employees.find(row => row.employee_id === id);
    if (employee) {
      setEditingEmployee(employee);
      setEditOpen(true);
    }
  };
  const onDeactivate = async (id: number) => {
    if (deactivateBusy.current) return;
    deactivateBusy.current = true;
    setDeactivating(true);
    setDeactivateError('');
    try {
      await removeEmployee(id);
      setConfirmId(null);
      setSnack({ visible: true, message: 'Employee deactivated' });
    } catch (failure) {
      setDeactivateError(adminErrorMessage(failure));
    } finally {
      deactivateBusy.current = false;
      setDeactivating(false);
    }
  };
  const toggleExpand = (id: number) => {
    LayoutAnimation.configureNext(LayoutAnimation.Presets.easeInEaseOut);
    setExpanded(prev => ({ ...prev, [id]: !prev[id] }));
  };
  if (loading) {
    return (
      <>
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', paddingTop: 24 }}>
          <ActivityIndicator />
          <Text style={{ marginTop: 8 }}>Loading employees…</Text>
        </View>
      </>
    );
  }
  if (error) {
    return (
      <>
        <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 }}>
          <Text>Error loading employees</Text>
          <Button mode="contained" style={{ marginTop: 12 }} onPress={() => fetchEmployees()}>
            Retry
          </Button>
        </View>
      </>
    );
  }
  return (
    <>
      <View style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 24 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 12 }}>
            <Text variant="titleLarge" style={{ flex: 1, fontWeight: '600' }}>
              User Management
            </Text>
            <Button mode="outlined" icon="plus" onPress={onAdd}>
              Add User
            </Button>
          </View>
          <Searchbar
            placeholder="Search by name or email"
            value={search}
            onChangeText={setSearch}
            style={{ marginBottom: 8 }}
          />
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', marginBottom: 8 }}>
            {(['active', 'inactive'] as const).map(s => (
              <Chip
                key={s}
                selected={statusFilter === s}
                onPress={() => setStatusFilter(s)}
                style={{ marginRight: 6, marginBottom: 6 }}
              >
                {s}
              </Chip>
            ))}
            <Divider style={{ marginHorizontal: 8 }} />
            <Chip
              selected={roleFilter === 'all'}
              onPress={() => setRoleFilter('all')}
              style={{ marginRight: 6, marginBottom: 6 }}
            >
              All roles
            </Chip>
            {roles.map(r => (
              <Chip
                key={r.role_id ?? `role-${r.name}`}
                selected={roleFilter === r.role_id}
                onPress={() => setRoleFilter(r.role_id as number)}
                style={{ marginRight: 6, marginBottom: 6 }}
              >
                {r.name}
              </Chip>
            ))}
          </View>

          {rows.map(r => (
            <Card
              key={r.employee_id}
              style={{ marginBottom: 10 }}
              onPress={() => toggleExpand(r.employee_id)}
            >
              <Card.Title
                title={r.name}
                subtitle={r.email}
                titleNumberOfLines={2}
                subtitleNumberOfLines={2}
                left={props => (
                  <Badge {...props} size={28} style={{ marginRight: 8 }}>
                    {r.roleName?.[0] ?? 'U'}
                  </Badge>
                )}
                right={() => (
                  <IconButton
                    icon={expanded[r.employee_id] ? 'chevron-up' : 'chevron-down'}
                    onPress={() => toggleExpand(r.employee_id)}
                    accessibilityLabel="More options"
                  />
                )}
              />
              <Card.Content>
                {expanded[r.employee_id] && (
                  <View style={{ marginTop: 6, marginBottom: 8 }}>
                    <Text>Username: {r.username || '—'}</Text>
                    <Text>Phone: {r.phone || '—'}</Text>
                    <Divider style={{ marginTop: 8 }} />
                  </View>
                )}
                <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}>
                  <Chip style={{ marginRight: 8 }} compact>
                    {r.roleName || 'No role'}
                  </Chip>
                  <View style={{ flexDirection: 'row', marginLeft: 'auto' }}>
                    <IconButton
                      icon="pencil"
                      onPress={() => onEdit(r.employee_id)}
                      accessibilityLabel="Edit"
                    />
                    {r.is_active && (
                      <IconButton
                        icon="account-off"
                        onPress={() => {
                          setDeactivateError('');
                          setConfirmId(r.employee_id);
                        }}
                        accessibilityLabel="account off"
                      />
                    )}
                  </View>
                </View>
                <Text>Status: {r.is_active ? 'Active' : 'Inactive'}</Text>
              </Card.Content>
            </Card>
          ))}
        </ScrollView>

        <Portal>
          {editOpen && (
            <EmployeeDialog
              employee={editingEmployee}
              roles={roles}
              addEmployee={addEmployee}
              editEmployee={editEmployee}
              onClose={() => setEditOpen(false)}
              onSaved={() => {
                setSnack({
                  visible: true,
                  message: editingEmployee ? 'Employee updated' : 'Employee created',
                });
                setEditOpen(false);
              }}
            />
          )}

          {/* Deactivate confirm */}
          <Dialog
            visible={confirmId !== null}
            dismissable={!deactivating}
            dismissableBackButton={!deactivating}
            onDismiss={closeDeactivate}
          >
            <Dialog.Title>Deactivate User</Dialog.Title>
            <Dialog.Content>
              <Text>Are you sure you want to deactivate this user?</Text>
              {!!deactivateError && (
                <Text accessibilityRole="alert" style={{ color: theme.colors.error }}>
                  {deactivateError}
                </Text>
              )}
            </Dialog.Content>
            <Dialog.Actions>
              <Button disabled={deactivating} onPress={closeDeactivate}>
                Cancel
              </Button>
              <Button
                disabled={deactivating}
                loading={deactivating}
                onPress={() => confirmId !== null && onDeactivate(confirmId)}
              >
                Deactivate
              </Button>
            </Dialog.Actions>
          </Dialog>

          <Snackbar
            visible={snack.visible}
            onDismiss={() => setSnack({ visible: false, message: '' })}
            duration={2500}
          >
            {snack.message}
          </Snackbar>
        </Portal>
      </View>
    </>
  );
}
