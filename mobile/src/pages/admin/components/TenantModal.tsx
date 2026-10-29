import { Formik, getIn } from 'formik';
import { useRef, useState } from 'react';
import { Modal, ScrollView, View } from 'react-native';
import type { TenantInfoUpdateRequest } from '../../../interfaces/admin';
import {
  Divider,
  List,
  Button as PaperButton,
  TextInput as PaperInput,
  Switch,
  Text,
  createStyles,
  useTheme,
} from '../../../ui';
import { adminErrorMessage } from '../employeeForm';
import { tenantInfoSchema } from '../tenantForm';
export default function TenantModal({
  visible,
  onClose,
  onSave,
  initialData,
}: {
  visible: boolean;
  onClose: () => void;
  onSave: (data: TenantInfoUpdateRequest) => Promise<void> | void;
  initialData: TenantInfoUpdateRequest;
}) {
  const styles = useStyles();
  const theme = useTheme();
  const busy = useRef(false);
  const [failure, setFailure] = useState('');
  const [pending, setPending] = useState(false);
  const close = () => {
    if (!busy.current) onClose();
  };
  return (
    <Modal visible={visible} animationType="slide" onRequestClose={close}>
      <ScrollView
        style={{ backgroundColor: theme.colors.background }}
        contentContainerStyle={[styles.container, { backgroundColor: theme.colors.background }]}
      >
        <Text style={[styles.header, { color: theme.colors.onSurface }]}>Edit Tenant Info</Text>
        <Formik
          initialValues={initialData}
          validationSchema={tenantInfoSchema}
          onSubmit={async (values, { setSubmitting }) => {
            if (busy.current) return;
            busy.current = true;
            setPending(true);
            setFailure('');
            try {
              await onSave(values);
              onClose();
            } catch (e: any) {
              setFailure(adminErrorMessage(e));
            } finally {
              busy.current = false;
              setPending(false);
              setSubmitting(false);
            }
          }}
        >
          {({
            handleChange,
            handleBlur,
            handleSubmit,
            values,
            errors,
            touched,
            isSubmitting,
            setFieldValue,
          }) => (
            <View>
              <PaperInput
                disabled={isSubmitting || pending}
                mode="outlined"
                label="Name"
                value={values.name}
                onChangeText={handleChange('name')}
                onBlur={handleBlur('name')}
                style={styles.input}
              />
              {touched.name && !!errors.name && (
                <Text style={[styles.error, { color: theme.colors.error }]}>
                  {String(errors.name)}
                </Text>
              )}

              <PaperInput
                disabled={isSubmitting || pending}
                mode="outlined"
                label="Email"
                value={values.email}
                onChangeText={handleChange('email')}
                onBlur={handleBlur('email')}
                keyboardType="email-address"
                style={styles.input}
              />
              {touched.email && !!errors.email && (
                <Text style={[styles.error, { color: theme.colors.error }]}>
                  {String(errors.email)}
                </Text>
              )}

              <PaperInput
                disabled={isSubmitting || pending}
                mode="outlined"
                label="Phone"
                value={values.phone || ''}
                onChangeText={handleChange('phone')}
                onBlur={handleBlur('phone')}
                keyboardType="phone-pad"
                style={styles.input}
              />

              <PaperInput
                disabled={isSubmitting || pending}
                mode="outlined"
                label="Address"
                value={values.address || ''}
                onChangeText={handleChange('address')}
                onBlur={handleBlur('address')}
                style={styles.input}
              />
              <View style={{ flexDirection: 'row', gap: 8 }}>
                <View style={{ flex: 1 }}>
                  <PaperInput
                    disabled={isSubmitting || pending}
                    mode="outlined"
                    label="City"
                    value={values.city || ''}
                    onChangeText={handleChange('city')}
                    onBlur={handleBlur('city')}
                    style={styles.input}
                  />
                </View>
                <View style={{ width: 100 }}>
                  <PaperInput
                    disabled={isSubmitting || pending}
                    mode="outlined"
                    label="State"
                    value={values.state || ''}
                    onChangeText={handleChange('state')}
                    onBlur={handleBlur('state')}
                    style={styles.input}
                  />
                </View>
                <View style={{ width: 120 }}>
                  <PaperInput
                    disabled={isSubmitting || pending}
                    mode="outlined"
                    label="Zip"
                    value={values.zip_code || ''}
                    onChangeText={handleChange('zip_code')}
                    onBlur={handleBlur('zip_code')}
                    keyboardType="numeric"
                    style={styles.input}
                  />
                </View>
              </View>

              <Divider style={{ marginVertical: 8 }} />
              <List.Subheader>Hours of Operation</List.Subheader>
              {/* Quick-action chips removed per request; edit hours per day below. */}

              {values.hours_of_operation.map((dh, idx) => (
                <View key={dh.day} style={styles.hoursRowItem}>
                  <Text style={[styles.hoursDay, { color: theme.colors.onSurface }]}>{dh.day}</Text>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <Text style={{ marginRight: 6, color: theme.colors.onSurface }}>Closed</Text>
                    <Switch
                      disabled={isSubmitting || pending}
                      value={dh.is_closed}
                      onValueChange={v => {
                        void setFieldValue(`hours_of_operation.${idx}.is_closed`, v);
                      }}
                    />
                  </View>
                  <View style={{ flexDirection: 'row', gap: 8, flex: 1 }}>
                    <PaperInput
                      mode="outlined"
                      label="Open"
                      value={dh.open_time || ''}
                      onChangeText={t => setFieldValue(`hours_of_operation.${idx}.open_time`, t)}
                      placeholder="HH:MM"
                      disabled={isSubmitting || pending || dh.is_closed}
                      style={[styles.input, { flex: 1 }]}
                    />
                    <PaperInput
                      mode="outlined"
                      label="Close"
                      value={dh.close_time || ''}
                      onChangeText={t => setFieldValue(`hours_of_operation.${idx}.close_time`, t)}
                      placeholder="HH:MM"
                      disabled={isSubmitting || pending || dh.is_closed}
                      style={[styles.input, { flex: 1 }]}
                    />
                  </View>
                  {(['open_time', 'close_time'] as const).map(field => {
                    const message = getIn(errors, `hours_of_operation.${idx}.${field}`);
                    return typeof message === 'string' ? (
                      <Text
                        key={field}
                        accessibilityRole="alert"
                        style={{ color: theme.colors.error }}
                      >
                        {message}
                      </Text>
                    ) : null;
                  })}
                </View>
              ))}

              {!!failure && (
                <Text
                  accessibilityRole="alert"
                  style={{ color: theme.colors.error, marginVertical: 12 }}
                >
                  {failure}
                </Text>
              )}
              <View style={styles.buttonRow}>
                <PaperButton
                  mode="text"
                  onPress={close}
                  disabled={isSubmitting || pending}
                  style={[styles.button, styles.buttonLeft]}
                  contentStyle={{ paddingVertical: 8 }}
                >
                  Cancel
                </PaperButton>
                <PaperButton
                  mode="contained"
                  onPress={handleSubmit as any}
                  loading={isSubmitting || pending}
                  disabled={isSubmitting || pending}
                  style={[styles.button, styles.buttonRight]}
                  contentStyle={{ paddingVertical: 8 }}
                >
                  Save
                </PaperButton>
              </View>
            </View>
          )}
        </Formik>
      </ScrollView>
    </Modal>
  );
}
const useStyles = createStyles(theme => ({
  container: { padding: 24, flexGrow: 1 },
  header: { fontSize: 22, fontWeight: '700', marginBottom: 16 },
  input: { marginBottom: 10 },
  error: { marginBottom: 8 },
  buttonRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 16 },
  button: { flex: 1 },
  buttonLeft: { marginRight: 8 },
  buttonRight: { marginLeft: 8 },
  hoursRowItem: { marginBottom: 12 },
  hoursDay: { fontWeight: '600', marginBottom: 6 },
}));
