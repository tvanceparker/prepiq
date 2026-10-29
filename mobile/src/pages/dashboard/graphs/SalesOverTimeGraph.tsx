import Svg from 'react-native-svg';
import { VictoryAxis, VictoryChart, VictoryLegend, VictoryLine } from 'victory-native';
import { useTheme } from '../../../ui';
import { chartSummary } from '../../../ui/chartData';
import { ChartFrame, victoryTheme } from '../../../ui/charts';
export interface SeriesPoint {
  x: Date;
  y: number;
}
export interface SalesSeries {
  key: string;
  color?: string;
  points: SeriesPoint[];
}
export function SalesOverTimeGraph({
  series,
  xMin,
  xMax,
  yMax,
}: {
  series: SalesSeries[];
  xMin: Date;
  xMax: Date;
  yMax: number;
}) {
  const theme = useTheme();
  const colors = theme.colors.chart;
  const summary = series
    .map(
      item =>
        `${item.key}: ${chartSummary(item.points.map(point => ({ label: point.x.toLocaleDateString(), value: point.y })))}`
    )
    .join(' ');
  return (
    <ChartFrame label="Sales over time" summary={summary || 'No plotted series available.'}>
      <Svg height={240} width="100%" viewBox="0 0 400 240">
        <VictoryChart
          standalone={false}
          width={400}
          height={240}
          theme={victoryTheme(theme)}
          scale={{ x: 'time' }}
          domain={{ x: [xMin, xMax], y: [0, yMax] }}
          padding={{ left: 50, right: 30, top: 60, bottom: 40 }}
        >
          <VictoryAxis
            fixLabelOverlap
            tickFormat={(value: any) => {
              const day = new Date(value);
              return Number.isNaN(day.getTime()) ? '' : `${day.getMonth() + 1}/${day.getDate()}`;
            }}
            tickCount={5}
          />
          <VictoryAxis dependentAxis tickFormat={(value: any) => `${Math.round(Number(value))}`} />
          {series.map((item, index) => (
            <VictoryLine
              key={item.key}
              data={item.points}
              x="x"
              y="y"
              interpolation="monotoneX"
              style={{
                data: {
                  stroke: colors[index % colors.length],
                  strokeWidth: 2.5,
                  strokeDasharray: index % 2 ? '6,3' : undefined,
                },
              }}
            />
          ))}
          <VictoryLegend
            x={60}
            y={18}
            orientation="horizontal"
            gutter={12}
            itemsPerRow={3}
            data={series.map((item, index) => ({
              name: item.key,
              symbol: { fill: colors[index % colors.length] },
            }))}
          />
        </VictoryChart>
      </Svg>
    </ChartFrame>
  );
}
