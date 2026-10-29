import { useEffect, useMemo, useRef, useState } from 'react';
import { Animated, Easing, ScrollView, View } from 'react-native';
import DateSelector from '../../../components/DateSelector';
import { ActivityIndicator, Chip, Text, TouchableOpacity, useTheme } from '../../../ui';
import { chartSummary } from '../../../ui/chartData';
import { ChartFrame } from '../../../ui/charts';
import { useUpcomingForecast } from '../hooks/useUpcomingForecast';
// ...existing imports...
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
function formatDate(date: Date | string) {
  if (typeof date === 'string') {
    const [y, m, d] = date.split('-');
    return new Date(Number(y), Number(m) - 1, Number(d)).toLocaleDateString();
  }
  return date.toLocaleDateString();
}
function isoDate(d: Date) {
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}
// color utilities removed from this file (moved to ForecastAccuracy component)
export default function UpcomingForecastBasicMobile() {
  const theme = useTheme();
  const today = new Date();
  const end = new Date();
  end.setDate(end.getDate() + 2);
  const {
    startDate,
    setStartDate,
    endDate,
    setEndDate,
    mode,
    setMode,
    forecastTable,
    forecastTotals,
    topItems,
    forecastState,
    loading,
    error,
  } = useUpcomingForecast(today, end);
  const dayRange = Math.max(
    1,
    Math.round((endDate.getTime() - startDate.getTime()) / (1000 * 60 * 60 * 24)) + 1
  );
  const totalsPerDay = mode === 'per_day';
  const totalItemsSummary = useMemo(() => {
    if (mode !== 'total') return null;
    const sums: Record<string, number> = {};
    forecastTable.forEach((r: any) => {
      if (!r.menu_item_name) return;
      sums[r.menu_item_name] = (sums[r.menu_item_name] || 0) + r.forecasted_quantity;
    });
    return Object.entries(sums).map(([name, quantity]) => ({ name, quantity }));
  }, [forecastTable, mode]);
  // Build a unique list of menu items for filtering (per-day mode)
  const uniqueMenuItems = useMemo(() => {
    const names = new Set<string>();
    forecastTable.forEach((r: any) => {
      if (r?.menu_item_name) names.add(String(r.menu_item_name));
    });
    return Array.from(names).sort();
  }, [forecastTable]);
  const [selectedItems, setSelectedItems] = useState<string[]>([]);
  useEffect(() => {
    /* reset selection if data changes drastically */ setSelectedItems([]);
  }, [startDate, endDate]);
  // no forecast-accuracy logic in this component
  return (
    <ScrollView contentContainerStyle={{ padding: 16, paddingBottom: 32 }}>
      <Text style={{ fontSize: 22, fontWeight: '700', marginBottom: 12 }}>
        🔮 Forecast (Next {dayRange} Day{dayRange > 1 ? 's' : ''})
      </Text>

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
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginBottom: 6 }}>
            <Text style={{ fontWeight: '700', flex: 1 }}>
              {forecastState.forecast_status_message}
            </Text>
            <Chip compact>
              {getForecastSourceLabel(forecastState)} · {forecastState.forecast_status}
            </Chip>
          </View>
          {forecastState.forecast_generated_at && (
            <Text style={{ color: theme.colors.onSurfaceVariant, fontSize: 12 }}>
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

      {/* Date selector (forward presets, default showing next 3 days) */}
      <View style={{ marginBottom: 12 }}>
        <DateSelector
          label="Forecast Date Range"
          startDate={startDate}
          endDate={endDate}
          onStartDateChange={setStartDate}
          onEndDateChange={setEndDate}
          mode="range"
          direction="forward"
        />
      </View>

      <View style={{ flexDirection: 'row', marginBottom: 12 }}>
        <Toggle label="Per Day" active={totalsPerDay} onPress={() => setMode('per_day')} />
        <Toggle label="Full Range" active={!totalsPerDay} onPress={() => setMode('total')} />
      </View>
      {loading && <ActivityIndicator />}
      {error && <Text style={{ color: theme.colors.error }}>Failed to load forecast</Text>}
      {!loading && !error && (
        <>
          {/* Totals card with its own scroll area */}
          <View
            style={{
              backgroundColor: theme.colors.surface,
              padding: 12,
              borderRadius: 5,
              marginBottom: 16,
            }}
          >
            <Text style={{ fontWeight: '700', marginBottom: 8 }}>Totals</Text>
            {mode === 'per_day' ? (
              <ScrollView
                style={{ maxHeight: 240 }}
                nestedScrollEnabled
                scrollEnabled
                showsVerticalScrollIndicator
                contentContainerStyle={{ paddingBottom: 4 }}
              >
                {Array.isArray(forecastTotals) ? (
                  forecastTotals.map((t: any) => (
                    <View key={t.date} style={{ marginBottom: 8 }}>
                      <Text style={{ fontWeight: '600' }}>
                        {formatDate(t.date)}: {t.forecasted_quantity} items - $
                        {Number(t.forecasted_revenue || 0).toFixed(2)}
                      </Text>
                      {forecastTable
                        .filter((r: any) => r.date === t.date)
                        .map((r: any) => (
                          <Text
                            key={r.menu_item_name}
                            style={{ fontSize: 12, color: theme.colors.onSurfaceVariant }}
                          >
                            • {r.menu_item_name}: {r.forecasted_quantity}
                          </Text>
                        ))}
                    </View>
                  ))
                ) : (
                  <Text>No totals.</Text>
                )}
              </ScrollView>
            ) : (
              <>
                <Text style={{ fontWeight: '600' }}>
                  Total Items: {forecastTotals?.forecasted_quantity ?? 0}
                </Text>
                <Text style={{ fontWeight: '600' }}>
                  Total Revenue: ${(forecastTotals?.forecasted_revenue || 0).toFixed(2)}
                </Text>
                <ScrollView
                  style={{ maxHeight: 200 }}
                  nestedScrollEnabled
                  scrollEnabled
                  showsVerticalScrollIndicator
                  contentContainerStyle={{ paddingBottom: 4 }}
                >
                  {totalItemsSummary?.map(i => (
                    <Text
                      key={i.name}
                      style={{ fontSize: 12, color: theme.colors.onSurfaceVariant }}
                    >
                      • {i.name}: {i.quantity}
                    </Text>
                  ))}
                </ScrollView>
              </>
            )}
          </View>

          {/* Animated Top Items Bar Chart */}
          <View
            style={{
              backgroundColor: theme.colors.surface,
              padding: 12,
              borderRadius: 5,
              marginBottom: 16,
            }}
          >
            <Text style={{ fontWeight: '700', marginBottom: 8 }}>Top Items</Text>
            {topItems.length === 0 ? (
              <Text style={{ fontSize: 12, color: theme.colors.onSurfaceVariant }}>No data</Text>
            ) : (
              <AnimatedBarChart
                data={topItems.slice(0, 5)}
                valueKey="forecasted_quantity"
                labelKey="name"
              />
            )}
          </View>

          <View style={{ backgroundColor: theme.colors.surface, padding: 12, borderRadius: 5 }}>
            <Text style={{ fontWeight: '600', marginBottom: 8 }}>
              Forecast Table ({mode === 'per_day' ? 'Per Day' : 'Total'})
            </Text>
            {mode === 'per_day' && (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                style={{ marginBottom: 10 }}
              >
                <Chip
                  selected={selectedItems.length === 0}
                  onPress={() => {
                    setSelectedItems([]);
                  }}
                  style={{ marginRight: 8 }}
                >
                  All Items
                </Chip>
                {uniqueMenuItems.map(name => (
                  <Chip
                    key={name}
                    selected={selectedItems.includes(name)}
                    onPress={() =>
                      setSelectedItems(prev =>
                        prev.includes(name) ? prev.filter(n => n !== name) : [...prev, name]
                      )
                    }
                    style={{ marginRight: 8 }}
                  >
                    {name}
                  </Chip>
                ))}
              </ScrollView>
            )}
            {forecastTable
              .filter(
                (r: any) =>
                  mode !== 'per_day' ||
                  selectedItems.length === 0 ||
                  selectedItems.includes(String(r.menu_item_name))
              )
              .slice(0, 100)
              .map((r: any, i: number) => (
                <View
                  key={i}
                  style={{
                    flexDirection: 'row',
                    justifyContent: 'space-between',
                    marginBottom: 4,
                  }}
                >
                  <Text style={{ flex: 1 }}>{r.menu_item_name}</Text>
                  {mode === 'per_day' && <Text style={{ width: 80 }}>{formatDate(r.date)}</Text>}
                  <Text style={{ width: 60, textAlign: 'right' }}>{r.forecasted_quantity}</Text>
                </View>
              ))}
          </View>
        </>
      )}
    </ScrollView>
  );
}
function Toggle({
  label,
  active,
  onPress,
}: {
  label: string;
  active: boolean;
  onPress: () => void;
}) {
  const theme = useTheme();
  return (
    <TouchableOpacity
      onPress={onPress}
      style={{
        backgroundColor: active ? theme.colors.primary : theme.colors.surfaceVariant,
        paddingVertical: 8,
        paddingHorizontal: 14,
        borderRadius: 5,
        marginRight: 8,
      }}
    >
      <Text
        style={{ color: active ? theme.colors.onPrimary : theme.colors.onSurface, fontSize: 12 }}
      >
        {label}
      </Text>
    </TouchableOpacity>
  );
}
function AnimatedBarChart({
  data,
  valueKey,
  labelKey,
}: {
  data: any[];
  valueKey: string;
  labelKey: string;
}) {
  const [containerWidth, setContainerWidth] = useState(0);
  const max = Math.max(1, ...data.map(d => Number(d[valueKey] || 0)));
  return (
    <ChartFrame
      label="Top forecasted items"
      summary={chartSummary(
        data.map(row => ({ label: String(row[labelKey]), value: Number(row[valueKey]) }))
      )}
    >
      <View onLayout={e => setContainerWidth(e.nativeEvent.layout.width)}>
        {data.map((d, idx) => (
          <BarRow
            key={String(d[labelKey])}
            label={String(d[labelKey])}
            value={Number(d[valueKey] || 0)}
            max={max}
            containerWidth={containerWidth}
            delay={idx * 80}
          />
        ))}
      </View>
    </ChartFrame>
  );
}
function BarRow({
  label,
  value,
  max,
  containerWidth,
  delay = 0,
}: {
  label: string;
  value: number;
  max: number;
  containerWidth: number;
  delay?: number;
}) {
  const animated = useRef(new Animated.Value(0)).current;
  const theme = useTheme();
  useEffect(() => {
    animated.setValue(0);
    Animated.timing(animated, {
      toValue: value / max,
      duration: theme.animation.scale ? 120 : 0,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: false,
      delay: theme.animation.scale ? delay : 0,
    }).start();
  }, [value, max, delay, theme.animation.scale]);
  const barWidth = animated.interpolate({
    inputRange: [0, 1],
    outputRange: [0, Math.max(0, containerWidth - 100)],
  });
  return (
    <View style={{ marginBottom: 10 }}>
      <View
        style={{
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 4,
        }}
      >
        <Text style={{ flex: 1, marginRight: 8 }}>{label}</Text>
        <Text
          style={{
            width: 80,
            textAlign: 'right',
            fontVariant: ['tabular-nums'],
          }}
        >
          {value}
        </Text>
      </View>
      <View
        style={{
          height: 10,
          backgroundColor: theme.colors.surfaceVariant,
          borderRadius: 5,
          overflow: 'hidden',
        }}
      >
        <Animated.View
          style={{
            height: '100%',
            width: barWidth,
            backgroundColor: theme.colors.primary,
          }}
        />
      </View>
    </View>
  );
}
