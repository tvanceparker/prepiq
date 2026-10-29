import React from 'react';
import { View } from 'react-native';
import Svg, { Rect, Text as SvgText } from 'react-native-svg';
import { VictoryTheme } from 'victory-native';
import { chartSummary, layoutTreemap, type ChartValue } from './chartData';
import { Text } from './index';
import { useTheme, type ConsoleTheme } from './theme';

export function victoryTheme(theme: ConsoleTheme): typeof VictoryTheme.grayscale {
  const base = VictoryTheme.grayscale;
  const labels = { fill: theme.colors.text, fontSize: 12, fontFamily: 'System' };
  return {
    ...base,
    axis: {
      ...base.axis,
      style: {
        ...base.axis?.style,
        axis: { stroke: theme.colors.border },
        ticks: { stroke: theme.colors.border, size: 4 },
        grid: { stroke: theme.colors.border, strokeDasharray: '3,4' },
        tickLabels: { ...labels, fill: theme.colors.muted, padding: 5 },
        axisLabel: { ...labels, padding: 28 },
      },
    },
    legend: { ...base.legend, style: { ...base.legend?.style, labels, title: labels } },
    pie: {
      ...base.pie,
      colorScale: [...theme.colors.chart],
      style: { ...base.pie?.style, labels, data: { stroke: theme.colors.surface, strokeWidth: 2 } },
    },
    line: {
      ...base.line,
      style: { data: { stroke: theme.colors.chart[0], strokeWidth: 2.5 }, labels },
    },
    bar: { ...base.bar, style: { data: { fill: theme.colors.chart[0] }, labels } },
    tooltip: {
      ...base.tooltip,
      flyoutStyle: { fill: theme.colors.raised, stroke: theme.colors.controlBorder },
      style: labels,
    },
  };
}

export function TreemapChart({ values }: { values: ChartValue[] }) {
  const theme = useTheme();
  const cells = layoutTreemap(values, 400, 240);
  return (
    <ChartFrame label="Menu mix treemap" summary={chartSummary(values)}>
      <Svg width="100%" height={240} viewBox="0 0 400 240">
        {cells.map(cell => (
          <React.Fragment key={`${cell.label}:${cell.index}`}>
            <Rect
              x={cell.x}
              y={cell.y}
              width={cell.width}
              height={cell.height}
              fill={theme.colors.chart[cell.index % theme.colors.chart.length]}
              stroke={theme.colors.surface}
              strokeWidth={2}
            />
            {cell.width > 65 && cell.height > 30 && (
              <SvgText x={cell.x + 8} y={cell.y + 20} fill={theme.colors.onAccent} fontSize={12}>
                {cell.label.slice(0, Math.floor(cell.width / 8))}
              </SvgText>
            )}
          </React.Fragment>
        ))}
      </Svg>
      {cells.map(cell => (
        <Text key={`${cell.label}:${cell.index}`} variant="bodySmall">
          {cell.label}: {cell.value.toLocaleString()}
        </Text>
      ))}
    </ChartFrame>
  );
}

export function ChartFrame({
  label,
  summary,
  children,
}: {
  label: string;
  summary: string;
  children: React.ReactNode;
}) {
  const theme = useTheme();
  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={`${label}. ${summary}`}
      style={{ marginVertical: 8 }}
    >
      <View importantForAccessibility="no-hide-descendants" accessibilityElementsHidden>
        {children}
      </View>
      <Text
        accessible={false}
        variant="bodySmall"
        style={{ color: theme.colors.muted, marginTop: 8 }}
      >
        {summary}
      </Text>
    </View>
  );
}
