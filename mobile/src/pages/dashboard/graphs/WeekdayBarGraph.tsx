import Svg from 'react-native-svg';
import { VictoryAxis, VictoryBar, VictoryChart } from 'victory-native';
import { useTheme } from '../../../ui';
import { chartSummary } from '../../../ui/chartData';
import { ChartFrame, victoryTheme } from '../../../ui/charts';
export function WeekdayBarGraph({
  labels,
  values,
  color,
}: {
  labels: string[];
  values: number[];
  color?: string;
}) {
  const theme = useTheme();
  const data = labels.map((label, index) => ({ x: label, y: values[index] || 0 }));
  const max = Math.max(0, ...data.map(point => Math.abs(point.y)));
  return (
    <ChartFrame
      label="Values by day"
      summary={chartSummary(data.map(point => ({ label: point.x, value: point.y })))}
    >
      <Svg height={220} width="100%" viewBox="0 0 400 220">
        <VictoryChart
          standalone={false}
          width={400}
          height={220}
          theme={victoryTheme(theme)}
          categories={{ x: labels }}
          domainPadding={{ x: [24, 24], y: 12 }}
          padding={{ left: 48, right: 32, top: 10, bottom: 48 }}
          domain={{ y: [0, max > 0 ? max * 1.15 : 1] }}
        >
          <VictoryAxis
            offsetY={48}
            tickValues={labels.filter(
              (_, index) => index % Math.max(1, Math.ceil(labels.length / 7)) === 0
            )}
            fixLabelOverlap
          />
          <VictoryAxis dependentAxis tickFormat={value => `${Math.round(Number(value))}`} />
          <VictoryBar
            data={data}
            style={{ data: { fill: color || theme.colors.chart[0] } }}
            barRatio={0.82}
          />
        </VictoryChart>
      </Svg>
    </ChartFrame>
  );
}
