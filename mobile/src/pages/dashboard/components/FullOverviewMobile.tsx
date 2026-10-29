import { ScrollView, View } from 'react-native';
import type { FullDailyOverviewDTO } from '../../../interfaces/dashboard';
import { Button, Card, Chip, Text, createStyles, useTheme } from '../../../ui';
const money = (value: number) =>
  `$${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
export default function FullOverviewMobile({
  data,
  navigation,
}: {
  data: FullDailyOverviewDTO;
  navigation?: any;
}) {
  const theme = useTheme();
  const styles = useStyles();
  const forecast = data.forecasted_sales_today;
  const stock = data.inventory_summary;
  const prep = data.batch_recipe_summary;
  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Text variant="labelLarge" style={{ color: theme.colors.primary }}>
        OPERATIONS / TODAY
      </Text>
      <Text variant="headlineMedium" accessibilityRole="header">
        Daily overview
      </Text>
      <Text style={styles.muted}>
        Forecast, inventory, production and deliveries from your current restaurant.
      </Text>
      <View style={styles.grid}>
        <Metric
          label="Forecast revenue"
          value={forecast ? money(forecast.forecasted_revenue) : 'Unavailable'}
        />
        <Metric
          label="Forecast units"
          value={forecast ? String(forecast.forecasted_quantity) : 'Unavailable'}
        />
        <Metric
          label="Yesterday’s accuracy"
          value={
            data.accuracy_yesterday?.accuracy_percent != null
              ? `${data.accuracy_yesterday.accuracy_percent.toFixed(1)}%`
              : 'Unavailable'
          }
        />
        <Metric
          label="Stock requiring attention"
          value={String(stock.critical_stock + stock.low_stock)}
        />
      </View>
      <Card>
        <Card.Title title="Stock health" />
        <Card.Content>
          <Text>
            {stock.healthy_stock} healthy · {stock.low_stock} low · {stock.critical_stock} critical
          </Text>
          <Text style={styles.muted}>Current supplier estimate: {money(stock.total_value)}</Text>
          {data.inventory_alerts.length ? (
            data.inventory_alerts.map(item => (
              <View key={item.ingredient_id} style={styles.row}>
                <View style={{ flex: 1 }}>
                  <Text>{item.ingredient_name}</Text>
                  <Text style={styles.muted}>
                    {item.current_quantity} {item.unit} on hand · threshold {item.reorder_point}
                  </Text>
                </View>
                <Chip accessibilityLabel={`${item.ingredient_name}: ${item.status}`}>
                  {item.status}
                </Chip>
              </View>
            ))
          ) : (
            <Text style={styles.muted}>No stock alerts in the current overview.</Text>
          )}
          <Button onPress={() => navigation?.navigate('inventory_table')}>Review inventory</Button>
        </Card.Content>
      </Card>
      <Card>
        <Card.Title title="Prep today" />
        <Card.Content>
          <Text>
            {prep.completed_today} completed · {prep.pending_today} pending
          </Text>
          {data.prep_tasks_today.length ? (
            data.prep_tasks_today.map((task, index) => (
              <View key={`${task.batch_recipe_id}:${index}`} style={styles.row}>
                <View style={{ flex: 1 }}>
                  <Text>{task.batch_recipe_name}</Text>
                  <Text style={styles.muted}>
                    {task.completed_quantity} of {task.scheduled_quantity} scheduled · {task.status}
                  </Text>
                </View>
              </View>
            ))
          ) : (
            <Text style={styles.muted}>No prep tasks scheduled for today.</Text>
          )}
          <Button onPress={() => navigation?.navigate('prep_schedule')}>Open prep schedule</Button>
        </Card.Content>
      </Card>
      <Card>
        <Card.Title title="Expected deliveries" />
        <Card.Content>
          {data.expected_deliveries_today.length ? (
            data.expected_deliveries_today.map(order => (
              <View key={order.order_id} style={styles.row}>
                <View style={{ flex: 1 }}>
                  <Text>
                    PO #{order.order_id} · {order.supplier_name}
                  </Text>
                  <Text style={styles.muted}>
                    {order.total_items} lines · {order.expected_delivery_date} · {order.status}
                  </Text>
                </View>
                <Text>{money(order.total_order_price)}</Text>
              </View>
            ))
          ) : (
            <Text style={styles.muted}>No deliveries expected today.</Text>
          )}
          <Button onPress={() => navigation?.navigate('inventory_purchase-orders')}>
            Open purchase orders
          </Button>
        </Card.Content>
      </Card>
      <Card>
        <Card.Title title="Forecasted menu items" />
        <Card.Content>
          {data.top_5_items_today.length ? (
            data.top_5_items_today.map(item => (
              <View key={item.menu_item_id} style={styles.row}>
                <Text style={{ flex: 1 }}>{item.name}</Text>
                <Text>{item.forecasted_quantity} units</Text>
              </View>
            ))
          ) : (
            <Text style={styles.muted}>No forecast items available.</Text>
          )}
          <Text style={styles.muted}>
            {data.accuracy_yesterday?.note || 'Forecast accuracy is unavailable for yesterday.'}
          </Text>
          <Button onPress={() => navigation?.navigate('sales_upcoming')}>Explore forecast</Button>
        </Card.Content>
      </Card>
    </ScrollView>
  );
}
function Metric({ label, value }: { label: string; value: string }) {
  const styles = useStyles();
  return (
    <Card style={styles.metric}>
      <Card.Content>
        <Text style={styles.muted}>{label}</Text>
        <Text variant="titleLarge">{value}</Text>
      </Card.Content>
    </Card>
  );
}
const useStyles = createStyles(theme => ({
  page: { padding: 12, gap: 12, paddingBottom: 32, backgroundColor: theme.colors.background },
  muted: { color: theme.colors.onSurfaceVariant, marginVertical: 4 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  metric: { flexGrow: 1, flexBasis: '45%', minWidth: 140 },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: theme.colors.outlineVariant,
  },
}));
