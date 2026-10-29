import { useWindowDimensions } from 'react-native';
import { VictoryPie } from 'victory-native';
import { useTheme } from '../../../ui';
import { ChartFrame, victoryTheme } from '../../../ui/charts';
export function ChannelBreakdownPie({
  data,
}: {
  data: {
    x: string;
    y: number;
  }[];
}) {
  const theme = useTheme();
  const { width } = useWindowDimensions();
  const total = data.reduce((sum, row) => sum + row.y, 0);
  if (!data.length || total === 0) return null;
  const summary = data
    .map(row => `${row.x}: ${row.y.toLocaleString()} (${((row.y / total) * 100).toFixed(1)}%)`)
    .join('; ');
  return (
    <ChartFrame label="Sales channel breakdown" summary={summary}>
      <VictoryPie
        data={data}
        theme={victoryTheme(theme)}
        colorScale={[...theme.colors.chart]}
        width={Math.max(220, width - 80)}
        height={240}
        innerRadius={42}
        padding={36}
        labels={({ datum }) => `${datum.x}: ${Math.round((datum.y / total) * 100)}%`}
      />
    </ChartFrame>
  );
}
