import { useEffect, useMemo, useState } from 'react';
import { ScrollView, View } from 'react-native';
import Svg from 'react-native-svg';
import { VictoryAxis, VictoryChart, VictoryLine } from 'victory-native';
import DateSelector from '../../../components/DateSelector';
import { ActivityIndicator, Text, TouchableOpacity, createValues, useTheme } from '../../../ui';
import { chartSummary } from '../../../ui/chartData';
import { ChartFrame, victoryTheme } from '../../../ui/charts';
import { accuracyPercent, forecastAccuracySeries } from '../../../utils/forecastAccuracy';
import { useForecastAccuracy } from '../hooks/useForecastAccuracy';
const useCOLORS = createValues(theme => [...theme.colors.chart]);
function formatDate(d: Date) {
  return d.toISOString().split('T')[0];
}
function daysAgo(n: number) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d;
}
function getForecastSourceLabel(forecastState: any) {
  return forecastState?.forecast_source_type === 'eod' ? 'EOD' : 'On-demand';
}
function formatForecastTimestamp(value: string | null) {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toLocaleString();
}
function formatConfidence(value?: number | null) {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  return `${Math.round(value * 100)}% confidence`;
}
export default function ForecastAccuracyBasicMobile() {
  const COLORS = useCOLORS();
  const theme = useTheme();
  const [startDate, setStartDate] = useState(formatDate(daysAgo(7)));
  const [endDate, setEndDate] = useState(formatDate(new Date()));
  const {
    filteredChartData,
    filteredTableData,
    chartData,
    tableData,
    computedData,
    forecastState,
    selectedMenuItemIds,
    setSelectedMenuItemIds,
    loading,
    error,
  } = useForecastAccuracy(startDate, endDate);
  const allMenuItems = useMemo(() => {
    const combined = [...chartData, ...tableData, ...computedData];
    return Array.from(
      new Map(combined.map(({ menu_item_id, menu_item_name }) => [menu_item_id, menu_item_name]))
    );
  }, [chartData, tableData, computedData]);
  useEffect(() => {
    if (!selectedMenuItemIds.length && allMenuItems.length)
      setSelectedMenuItemIds(allMenuItems.map(([id]) => id));
  }, [allMenuItems, selectedMenuItemIds]);
  // build color map for menu items
  const colorMap = useMemo(() => {
    const m: Record<string, string> = {};
    allMenuItems.forEach(([id, name], idx) => {
      m[name] = COLORS[idx % COLORS.length] || COLORS[idx % COLORS.length];
    });
    return m;
  }, [allMenuItems, COLORS]);
  const series = useMemo(() => forecastAccuracySeries(filteredChartData), [filteredChartData]);
  const hasPlottedAccuracy = series.some(item => item.points.some(point => point.y !== null));
  return (
    <ScrollView contentContainerStyle={{ padding: 16 }}>
      <Text style={{ fontSize: 20, fontWeight: '600', marginBottom: 12 }}>Forecast Accuracy</Text>
      {forecastState && (
        <View
          style={{
            backgroundColor: theme.colors.surface,
            borderWidth: 1,
            borderColor:
              forecastState.forecast_status === 'ready'
                ? theme.colors.outline
                : forecastState.forecast_status === 'failed'
                  ? theme.colors.error
                  : theme.colors.warning,
            padding: 12,
            borderRadius: 5,
            marginBottom: 12,
          }}
        >
          <Text style={{ fontWeight: '700', marginBottom: 4 }}>
            {forecastState.forecast_status_message}
          </Text>
          <Text style={{ color: theme.colors.onSurfaceVariant, fontSize: 12 }}>
            {getForecastSourceLabel(forecastState)} · {forecastState.forecast_status}
          </Text>
          {forecastState.forecast_generated_at && (
            <Text style={{ color: theme.colors.onSurfaceVariant, fontSize: 12, marginTop: 4 }}>
              {forecastState.forecast_reused ? 'Reused' : 'Generated'}{' '}
              {getForecastSourceLabel(forecastState)} forecast on{' '}
              {formatForecastTimestamp(forecastState.forecast_generated_at)}
            </Text>
          )}
          {(forecastState.forecast_version ||
            forecastState.forecast_confidence_score !== undefined) && (
            <Text style={{ color: theme.colors.onSurfaceVariant, fontSize: 12, marginTop: 4 }}>
              {forecastState.forecast_version
                ? `Version ${forecastState.forecast_version}`
                : 'Version n/a'}
              {formatConfidence(forecastState.forecast_confidence_score)
                ? ` · ${formatConfidence(forecastState.forecast_confidence_score)}`
                : ''}
            </Text>
          )}
        </View>
      )}
      {/* Date selector */}
      <DateSelector
        label="Select Date Range"
        startDate={new Date(startDate)}
        endDate={new Date(endDate)}
        onStartDateChange={d => setStartDate(formatDate(d))}
        onEndDateChange={d => setEndDate(formatDate(d))}
        mode="range"
      />
      {/* Menu item filter pills */}
      <ScrollView horizontal style={{ marginBottom: 12 }} showsHorizontalScrollIndicator={false}>
        {allMenuItems.map(([id, name]) => (
          <TouchableOpacity
            key={id}
            onPress={() =>
              setSelectedMenuItemIds(prev =>
                prev.includes(id as number) ? prev.filter(x => x !== id) : [...prev, id as number]
              )
            }
            style={{
              backgroundColor: selectedMenuItemIds.includes(id as number)
                ? theme.colors.primary
                : theme.colors.surfaceVariant,
              paddingVertical: 6,
              paddingHorizontal: 10,
              borderRadius: 5,
              marginRight: 8,
            }}
          >
            <Text
              style={{
                fontSize: 12,
                color: selectedMenuItemIds.includes(id as number)
                  ? theme.colors.onPrimary
                  : theme.colors.onSurface,
              }}
            >
              {name}
            </Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
      {loading && <ActivityIndicator />}
      {error && <Text style={{ color: theme.colors.error }}>{String(error)}</Text>}
      {!loading && !error && (
        <>
          {/* Accuracy over time chart */}
          <View
            style={{
              backgroundColor: theme.colors.surface,
              padding: 12,
              borderRadius: 5,
              marginBottom: 16,
            }}
          >
            <Text style={{ fontWeight: '600', marginBottom: 8 }}>Forecast Accuracy Percentage</Text>
            {!hasPlottedAccuracy ? (
              <Text style={{ fontSize: 12, color: theme.colors.onSurfaceVariant }}>No data</Text>
            ) : (
              <>
                <ChartFrame
                  label="Forecast accuracy"
                  summary={chartSummary(
                    filteredChartData.map((point: any) => ({
                      label: point.menu_item_name + ' on ' + point.date,
                      value: accuracyPercent(point.error_percentage) ?? NaN,
                    })),
                    '%'
                  )}
                >
                  <Svg height={240} width="100%" viewBox="0 0 400 240">
                    <VictoryChart
                      standalone={false}
                      width={400}
                      height={240}
                      domain={{ y: [0, 100] }}
                      theme={victoryTheme(theme)}
                    >
                      <VictoryAxis
                        tickFormat={t => String(t).slice(5)}
                        style={{ tickLabels: { fontSize: 12 } }}
                      />
                      <VictoryAxis
                        dependentAxis
                        tickFormat={v => `${Number(v).toFixed(1)}%`}
                        style={{ tickLabels: { fontSize: 12 } }}
                      />
                      {series.map((item, idx) => (
                        <VictoryLine
                          key={item.key}
                          data={item.points}
                          style={{
                            data: { stroke: colorMap[item.label] || COLORS[idx % COLORS.length] },
                          }}
                        />
                      ))}
                    </VictoryChart>
                  </Svg>
                </ChartFrame>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  style={{ marginTop: 8 }}
                >
                  {series.map((item, i) => (
                    <View
                      key={item.key}
                      style={{ flexDirection: 'row', alignItems: 'center', marginRight: 12 }}
                    >
                      <View
                        style={{
                          width: 12,
                          height: 12,
                          backgroundColor: colorMap[item.label] || COLORS[i % COLORS.length],
                          borderRadius: 3,
                          marginRight: 6,
                        }}
                      />
                      <Text style={{ fontSize: 12 }}>{item.label}</Text>
                    </View>
                  ))}
                </ScrollView>
              </>
            )}
          </View>
          <View
            style={{
              backgroundColor: theme.colors.surface,
              padding: 12,
              borderRadius: 5,
              marginBottom: 16,
            }}
          >
            <Text style={{ fontWeight: '600', marginBottom: 8 }}>Accuracy Table</Text>
            <ScrollView style={{ maxHeight: 240 }} nestedScrollEnabled>
              {filteredTableData.length === 0 && (
                <Text style={{ fontSize: 12, color: theme.colors.onSurfaceVariant }}>No rows.</Text>
              )}
              {filteredTableData.map((row: any, i: number) => {
                const acc = accuracyPercent(row.error_percentage);
                return (
                  <View
                    key={i}
                    style={{
                      flexDirection: 'row',
                      justifyContent: 'space-between',
                      marginBottom: 6,
                      alignItems: 'center',
                    }}
                  >
                    <Text style={{ flex: 1 }}>{row.menu_item_name}</Text>
                    <Text style={{ width: 120 }}>{row.date ?? ''}</Text>
                    <Text style={{ width: 60, textAlign: 'right', fontWeight: '600' }}>
                      {acc === null ? 'Unavailable' : `${acc.toFixed(1)}%`}
                    </Text>
                  </View>
                );
              })}
            </ScrollView>
          </View>
        </>
      )}
    </ScrollView>
  );
}
