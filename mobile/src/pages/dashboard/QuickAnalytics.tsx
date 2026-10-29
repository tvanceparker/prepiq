import { ScrollView, View } from 'react-native';
import { ActivityIndicator, Button, Card, Chip, Text, useTheme } from '../../ui';
import { WeekdayBarGraph } from './graphs/WeekdayBarGraph';
import { useQuickAnalytics } from './hooks/useQuickAnalytics';
const money = (value: number) =>
  `$${value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
export default function QuickAnalytics() {
  const theme = useTheme();
  const { days, setDays, query } = useQuickAnalytics();
  const report = query.data;
  return (
    <ScrollView
      contentContainerStyle={{
        padding: 12,
        gap: 12,
        backgroundColor: theme.colors.background,
        paddingBottom: 32,
      }}
    >
      <Text variant="labelLarge" style={{ color: theme.colors.primary }}>
        SALES / PERFORMANCE
      </Text>
      <Text variant="headlineMedium" accessibilityRole="header">
        Quick analytics
      </Text>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {[1, 7, 30].map(range => (
          <Chip key={range} selected={days === range} onPress={() => setDays(range)}>
            {range === 1 ? 'Today' : `Last ${range} days`}
          </Chip>
        ))}
      </View>
      {query.isLoading && <ActivityIndicator accessibilityLabel="Loading sales analytics" />}
      {query.error && (
        <Card>
          <Card.Content>
            <Text accessibilityRole="alert">Sales analytics could not load.</Text>
            <Button onPress={() => query.refetch()}>Retry</Button>
          </Card.Content>
        </Card>
      )}
      {report && (
        <>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
            {[
              ['Sales estimate', money(report.summary.total_sales)],
              ['Units sold', report.summary.total_orders.toLocaleString()],
              ['Average per unit', money(report.summary.avg_order_value)],
            ].map(([label, value]) => (
              <Card key={label} style={{ flexGrow: 1, flexBasis: '45%' }}>
                <Card.Content>
                  <Text style={{ color: theme.colors.onSurfaceVariant }}>{label}</Text>
                  <Text variant="titleLarge">{value}</Text>
                </Card.Content>
              </Card>
            ))}
          </View>
          <Text style={{ color: theme.colors.onSurfaceVariant }}>
            Revenue uses current menu prices. The report’s order/customer counts approximate units
            sold.
          </Text>
          <Card>
            <Card.Title title="Sales by day" />
            <Card.Content>
              {report.daily_sales.some(day => day.sales !== 0) ? (
                <WeekdayBarGraph
                  labels={report.daily_sales.map(day => day.date.slice(5))}
                  values={report.daily_sales.map(day => day.sales)}
                />
              ) : (
                <Text>No sales recorded for this range.</Text>
              )}
              <Text style={{ color: theme.colors.onSurfaceVariant }}>
                {report.summary.wow_sales_change >= 0 ? '+' : ''}
                {report.summary.wow_sales_change.toFixed(1)}% compared with the previous {days}-day
                period.
              </Text>
            </Card.Content>
          </Card>
          {(
            [
              ['Top items', report.top_items],
              ['Bottom items', report.bottom_items],
            ] as const
          ).map(([title, items]) => (
            <Card key={title}>
              <Card.Title title={title} />
              <Card.Content>
                {items.length ? (
                  items.map((item, index) => (
                    <View
                      key={`${item.name}:${index}`}
                      style={{
                        flexDirection: 'row',
                        paddingVertical: 10,
                        gap: 8,
                        borderBottomWidth: 1,
                        borderBottomColor: theme.colors.outlineVariant,
                      }}
                    >
                      <View style={{ flex: 1 }}>
                        <Text>{item.name}</Text>
                        <Text style={{ color: theme.colors.onSurfaceVariant }}>
                          {item.units} units
                        </Text>
                      </View>
                      <Text>{money(item.revenue)}</Text>
                    </View>
                  ))
                ) : (
                  <Text>No item sales in this range.</Text>
                )}
              </Card.Content>
            </Card>
          ))}
          <Card>
            <Card.Title title="Units by local hour" />
            <Card.Content>
              {report.hourly_pattern.some(value => value > 0) ? (
                <WeekdayBarGraph
                  labels={report.hourly_pattern.map(
                    (_, hour) => `${String(hour).padStart(2, '0')}:00`
                  )}
                  values={report.hourly_pattern}
                />
              ) : (
                <Text>No hourly sales recorded for this range.</Text>
              )}
              <Text style={{ color: theme.colors.onSurfaceVariant }}>
                Units are grouped by the restaurant’s local sale hour. Category attribution is
                unavailable in this report.
              </Text>
            </Card.Content>
          </Card>
        </>
      )}
    </ScrollView>
  );
}
