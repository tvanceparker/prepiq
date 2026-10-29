import { useWindowDimensions } from 'react-native';
import { VictoryBar, VictoryChart, VictoryLabel } from 'victory-native';
import { useTheme } from '../../../ui';
import { chartSummary } from '../../../ui/chartData';
import { ChartFrame, victoryTheme } from '../../../ui/charts';
export function HeatmapPreviewGraph({
  items,
}: {
  items: {
    x: string;
    y: number;
  }[];
}) {
  const theme = useTheme();
  const { width } = useWindowDimensions();
  const height = Math.max(120, Math.min(360, items.length * 36 + 60));
  return (
    <ChartFrame
      label="Item demand comparison"
      summary={chartSummary(items.map(row => ({ label: row.x, value: row.y })))}
    >
      <VictoryChart
        horizontal
        theme={victoryTheme(theme)}
        width={Math.max(220, width - 80)}
        domainPadding={{ x: 20, y: 8 }}
        height={height}
        padding={{ left: 112, right: 28, top: 10, bottom: 30 }}
      >
        <VictoryBar
          data={items}
          x="x"
          y="y"
          style={{ data: { fill: theme.colors.chart[0] } }}
          labels={({ datum }) => `${Math.round(datum.y)}`}
          labelComponent={<VictoryLabel dx={-8} />}
        />
      </VictoryChart>
    </ChartFrame>
  );
}
