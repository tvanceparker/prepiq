import { ScrollView, View } from 'react-native';
import {
  VictoryAxis,
  VictoryChart,
  VictoryLegend,
  VictoryLine,
  VictoryVoronoiContainer,
} from 'victory-native';
import { ActivityIndicator, Card, Chip, createValues, Text, useTheme } from '../../ui';
import QueryFeedback from '../../ui/QueryFeedback';
import { chartSummary } from '../../ui/chartData';
import { ChartFrame, victoryTheme } from '../../ui/charts';
import { useIngredientCostTrends } from './hooks/useIngredientCostTrends';
const useColors = createValues(theme => [...theme.colors.chart]);
const currency = (value: number) => `$${(value ?? 0).toFixed(2)}`;
export default function IngredientTrends() {
  const colors = useColors();
  const theme = useTheme();
  const {
    startDate,
    endDate,
    granularity,
    setGranularity,
    query,
    plotSeries,
    topMovers,
    setQuickRange,
    labeledSeries,
    selectedSeriesKeys,
    toggleSeries,
  } = useIngredientCostTrends();
  const legendData = plotSeries.slice(0, 4).map((series, idx) => ({
    name: series.label,
    symbol: { fill: colors[idx % colors.length] },
  }));
  if (query.isError || (query.isLoading && !query.data))
    return (
      <QueryFeedback
        title="Ingredient cost trends"
        loading={query.isLoading}
        error={query.error}
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  return (
    <ScrollView contentContainerStyle={{ padding: 16, backgroundColor: theme.colors.background }}>
      <Card style={{ marginBottom: 12 }}>
        <Card.Content>
          <Text variant="labelSmall" style={{ color: theme.colors.primary }}>
            Profit & Waste Analytics
          </Text>
          <Text variant="headlineSmall" style={{ fontWeight: '700', marginTop: 4 }}>
            Ingredient Cost Trends
          </Text>
          <Text variant="bodySmall" style={{ marginTop: 6, color: theme.colors.onSurfaceVariant }}>
            Purchase order line costs, grouped by {granularity}. Quick filters help you spot spikes
            fast.
          </Text>
          <Text variant="bodySmall" style={{ marginTop: 6, fontWeight: '600' }}>
            {startDate} → {endDate}
          </Text>
        </Card.Content>
      </Card>

      <Card style={{ marginBottom: 12 }}>
        <Card.Content>
          <Text variant="titleSmall" style={{ marginBottom: 8, fontWeight: '700' }}>
            Range & granularity
          </Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
            {[30, 60, 90].map(days => (
              <Chip key={days} mode="outlined" onPress={() => setQuickRange(days)}>
                Last {days}d
              </Chip>
            ))}
          </View>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Chip
              selected={granularity === 'daily'}
              onPress={() => setGranularity('daily')}
              mode={granularity === 'daily' ? 'flat' : 'outlined'}
            >
              Daily
            </Chip>
            <Chip
              selected={granularity === 'weekly'}
              onPress={() => setGranularity('weekly')}
              mode={granularity === 'weekly' ? 'flat' : 'outlined'}
            >
              Weekly
            </Chip>
          </View>
        </Card.Content>
      </Card>

      <Card style={{ marginBottom: 12 }}>
        <Card.Content>
          <Text variant="titleSmall" style={{ marginBottom: 12, fontWeight: '700' }}>
            Ingredients to plot
          </Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 8 }}>
            {labeledSeries.slice(0, 10).map(series => (
              <Chip
                key={series.seriesKey}
                mode={selectedSeriesKeys.includes(series.seriesKey) ? 'flat' : 'outlined'}
                selected={selectedSeriesKeys.includes(series.seriesKey)}
                onPress={() => toggleSeries(series.seriesKey)}
              >
                {series.label}
              </Chip>
            ))}
            {labeledSeries.length === 0 && (
              <Text variant="bodySmall" style={{ color: theme.colors.onSurfaceVariant }}>
                Load data to pick ingredients.
              </Text>
            )}
          </View>
        </Card.Content>
      </Card>

      <Card style={{ marginBottom: 12 }}>
        <Card.Content>
          <Text variant="titleSmall" style={{ marginBottom: 12, fontWeight: '700' }}>
            Cost over time
          </Text>
          {query.isLoading || query.isFetching ? (
            <View style={{ alignItems: 'center', paddingVertical: 24 }}>
              <ActivityIndicator />
              <Text variant="bodySmall" style={{ marginTop: 8 }}>
                Loading purchase order lines…
              </Text>
            </View>
          ) : plotSeries.length === 0 ? (
            <Text variant="bodySmall" style={{ color: theme.colors.onSurfaceVariant }}>
              No purchase order lines in this range.
            </Text>
          ) : (
            <ChartFrame
              label="Ingredient cost trends"
              summary={plotSeries
                .map(
                  series =>
                    series.label +
                    ': ' +
                    chartSummary(series.data.map(point => ({ label: point.x, value: point.y })))
                )
                .join(' ')}
            >
              <VictoryChart
                height={320}
                padding={{ left: 60, right: 30, top: 30, bottom: 60 }}
                containerComponent={
                  <VictoryVoronoiContainer
                    labels={({ datum }) => `${datum.x}\n${currency(Number(datum.y))}`}
                    voronoiDimension="x"
                  />
                }
                theme={victoryTheme(theme)}
              >
                <VictoryLegend
                  x={40}
                  y={0}
                  orientation="horizontal"
                  gutter={12}
                  itemsPerRow={2}
                  data={legendData}
                />
                <VictoryAxis
                  tickFormat={t => t.slice(5)}
                  style={{ tickLabels: { angle: 0, fontSize: 12 } }}
                />
                <VictoryAxis
                  dependentAxis
                  tickFormat={t => `$${Number(t).toFixed(0)}`}
                  style={{ tickLabels: { fontSize: 12 } }}
                />
                {plotSeries.map((series, idx) => (
                  <VictoryLine
                    key={series.label}
                    data={series.data}
                    x="x"
                    y="y"
                    interpolation="monotoneX"
                    style={{ data: { stroke: colors[idx % colors.length], strokeWidth: 2.5 } }}
                  />
                ))}
              </VictoryChart>
            </ChartFrame>
          )}
        </Card.Content>
      </Card>

      <Card style={{ marginBottom: 16 }}>
        <Card.Content>
          <Text variant="titleSmall" style={{ marginBottom: 8, fontWeight: '700' }}>
            Movers to watch
          </Text>
          {topMovers.map(mover => (
            <View
              key={mover.id}
              style={{
                flexDirection: 'row',
                justifyContent: 'space-between',
                alignItems: 'center',
                paddingVertical: 10,
              }}
            >
              <View style={{ flex: 1, paddingRight: 12 }}>
                <Text variant="bodyLarge" style={{ fontWeight: '700' }}>
                  {mover.name}
                </Text>
              </View>
              <Chip mode="outlined" selected={mover.changePct > 0} style={{ minWidth: 90 }}>
                {mover.changePct >= 0 ? '+' : ''}
                {mover.changePct.toFixed(1)}%
              </Chip>
            </View>
          ))}
          {topMovers.length === 0 && (
            <Text variant="bodySmall" style={{ color: theme.colors.onSurfaceVariant }}>
              Need more buckets to calculate movers.
            </Text>
          )}
        </Card.Content>
      </Card>
    </ScrollView>
  );
}
