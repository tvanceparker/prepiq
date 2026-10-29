import { View } from 'react-native';
import { ActivityIndicator, Button, Card, Text, useTheme } from './index';

export default function QueryFeedback({
  title,
  loading,
  error,
  onRetry,
}: {
  title: string;
  loading?: boolean;
  error?: unknown;
  onRetry: () => void;
}) {
  const theme = useTheme();
  return (
    <View style={{ padding: 16, flex: 1, backgroundColor: theme.colors.background }}>
      <Card>
        <Card.Content>
          <Text variant="titleLarge">{title}</Text>
          {loading ? (
            <View
              accessibilityRole="progressbar"
              accessibilityLabel={`Loading ${title}`}
              style={{ paddingVertical: 24 }}
            >
              <ActivityIndicator />
              <Text style={{ marginTop: 12 }}>Loading report…</Text>
            </View>
          ) : (
            <>
              <Text
                accessibilityRole="alert"
                style={{ marginVertical: 12, color: theme.colors.error }}
              >
                {error instanceof Error ? error.message : 'Unable to load this report.'}
              </Text>
              <Button mode="outlined" onPress={onRetry}>
                Retry
              </Button>
            </>
          )}
        </Card.Content>
      </Card>
    </View>
  );
}
