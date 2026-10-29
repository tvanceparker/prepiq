import { useState } from 'react';
import { KeyboardAvoidingView, Platform, ScrollView } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import AppearanceSelector from '../../components/AppearanceSelector';
import { ActivityIndicator, Button, Card, Text, TextInput, useTheme } from '../../ui';
import { useLogin } from './hooks/useLogin';
export default function LoginScreen() {
  const theme = useTheme();
  const insets = useSafeAreaInsets();
  const { handleLogin, loading, error, setError } = useLogin();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const onSubmit = () => handleLogin(username, password);
  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: theme.colors.background }}
    >
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{
          flexGrow: 1,
          backgroundColor: theme.colors.background,
          alignItems: 'center',
          justifyContent: 'center',
          padding: 24,
          paddingTop: insets.top + 24,
          paddingBottom: insets.bottom + 24,
        }}
      >
        <Card style={{ width: '100%', maxWidth: 400 }} mode="elevated">
          <Card.Title
            title="PrepIQ"
            subtitle="Operations console · Sign in"
            titleVariant="titleLarge"
          />
          <Card.Content>
            <TextInput
              label="Username"
              mode="outlined"
              autoCapitalize="none"
              value={username}
              onChangeText={t => {
                setUsername(t);
                if (error) setError('');
              }}
              style={{ marginBottom: 12 }}
              autoComplete="username"
            />
            <TextInput
              label="Password"
              mode="outlined"
              secureTextEntry
              value={password}
              onChangeText={t => {
                setPassword(t);
                if (error) setError('');
              }}
              style={{ marginBottom: 4 }}
              autoComplete="password"
              onSubmitEditing={onSubmit}
              returnKeyType="go"
            />
            {error ? (
              <Text
                accessibilityRole="alert"
                style={{ color: theme.colors.error, marginBottom: 8 }}
              >
                {error}
              </Text>
            ) : null}
            <Button
              mode="contained"
              onPress={onSubmit}
              disabled={loading}
              style={{ marginTop: 8, paddingVertical: 4 }}
            >
              {loading ? <ActivityIndicator accessibilityLabel="Signing in" /> : 'Sign in'}
            </Button>
            <AppearanceSelector />
          </Card.Content>
        </Card>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
