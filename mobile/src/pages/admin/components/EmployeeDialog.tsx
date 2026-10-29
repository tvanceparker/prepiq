import { ScrollView, View, useWindowDimensions } from 'react-native';
import { Button, Checkbox, Chip, Dialog, Text, TextInput, useTheme } from '../../../ui';
import { useEmployeeEditor, type EmployeeEditorOptions } from '../hooks/useEmployeeEditor';

export default function EmployeeDialog(props: EmployeeEditorOptions) {
  const h = useEmployeeEditor(props);
  const theme = useTheme();
  const { height } = useWindowDimensions();
  return (
    <Dialog visible dismissable={!h.pending} dismissableBackButton={!h.pending} onDismiss={h.close}>
      <Dialog.Title>{props.employee ? 'Edit User' : 'Add User'}</Dialog.Title>
      <Dialog.ScrollArea style={{ maxHeight: height * 0.6 }}>
        <ScrollView
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={{ padding: 16, gap: 10 }}
        >
          <TextInput
            label="Name"
            value={h.form.name}
            onChangeText={value => h.change('name', value)}
            disabled={h.pending}
          />
          <TextInput
            label="Username"
            value={h.form.username}
            autoCapitalize="none"
            autoComplete="username"
            onChangeText={value => h.change('username', value)}
            disabled={h.pending}
          />
          <TextInput
            label="Email"
            value={h.form.email}
            autoCapitalize="none"
            keyboardType="email-address"
            onChangeText={value => h.change('email', value)}
            disabled={h.pending}
          />
          <TextInput
            label="Phone (optional)"
            value={h.form.phone}
            keyboardType="phone-pad"
            onChangeText={value => h.change('phone', value)}
            disabled={h.pending}
          />
          <TextInput
            label="Pay rate (optional)"
            value={h.form.pay_rate}
            keyboardType="decimal-pad"
            onChangeText={value => h.change('pay_rate', value)}
            disabled={h.pending}
          />
          <Text>Employment type</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {[...new Set(['hourly', 'salary', h.form.employment_type])]
              .filter(Boolean)
              .map(type => (
                <Chip
                  key={type}
                  selected={h.form.employment_type === type}
                  onPress={() => h.change('employment_type', type)}
                  disabled={h.pending}
                >
                  {type}
                </Chip>
              ))}
          </View>
          <Text>Role · choose explicitly</Text>
          <View
            accessibilityRole="radiogroup"
            accessibilityLabel="Employee role"
            style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}
          >
            {props.roles
              .filter(role => role.role_id !== null)
              .map(role => (
                <Chip
                  key={role.role_id}
                  accessibilityRole="radio"
                  accessibilityState={{
                    checked: h.form.role_id === role.role_id,
                    disabled: h.pending,
                  }}
                  selected={h.form.role_id === role.role_id}
                  onPress={() => h.change('role_id', role.role_id)}
                  disabled={h.pending}
                >
                  {role.name}
                </Chip>
              ))}
          </View>
          <TextInput
            label={props.employee ? 'New password (leave blank to keep)' : 'Password'}
            value={h.form.password}
            secureTextEntry
            autoComplete="new-password"
            onChangeText={value => h.change('password', value)}
            disabled={h.pending}
          />
          {props.employee && (
            <Checkbox.Item
              label="Active account"
              status={h.form.is_active ? 'checked' : 'unchecked'}
              onPress={() => h.change('is_active', !h.form.is_active)}
              disabled={h.pending}
            />
          )}
          {!!h.error && (
            <Text accessibilityRole="alert" style={{ color: theme.colors.error }}>
              {h.error}
            </Text>
          )}
        </ScrollView>
      </Dialog.ScrollArea>
      <Dialog.Actions>
        <Button disabled={h.pending} onPress={h.close}>
          Cancel
        </Button>
        <Button loading={h.pending} disabled={h.pending} onPress={() => void h.save()}>
          Save
        </Button>
      </Dialog.Actions>
    </Dialog>
  );
}
