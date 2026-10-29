import React from 'react';
import { useInsightsOptimization } from './hooks/useInsightsOptimization';
import { Workspace, WorkspaceHeader, Panel } from '../../ui/workspace';
import { Button, Field, Notice } from '../../ui/controls';
import styles from '../sales/Reports.module.css';
export default function InsightsOptimization() {
  const { startDate, endDate, setStartDate, setEndDate, query, insights, setQuickRange } =
    useInsightsOptimization();
  return (
    <Workspace>
      <WorkspaceHeader
        title="Insights & Optimization"
        description="Actions derived from recorded waste and costs."
      />
      <Panel title="Report window">
        <div className={styles.row}>
          {[14, 30, 60].map(days => (
            <Button key={days} size="small" onPress={() => setQuickRange(days)}>
              Last {days}d
            </Button>
          ))}
          <Field
            label="Start date"
            type="date"
            value={startDate}
            onChange={event => setStartDate(event.target.value)}
          />
          <Field
            label="End date"
            type="date"
            value={endDate}
            onChange={event => setEndDate(event.target.value)}
          />
        </div>
      </Panel>
      {query.isFetching && <Notice live>Loading optimization insights…</Notice>}
      {query.error && (
        <Notice tone="error">
          Unable to load insights. <Button onPress={() => query.refetch()}>Retry</Button>
        </Notice>
      )}
      {query.data && !insights.length && <Notice>No insights to display for this window.</Notice>}
      {insights.map((insight, index) => (
        <Panel title={insight.title} key={`${insight.title}-${index}`}>
          <Notice
            tone={
              insight.severity === 'critical'
                ? 'error'
                : insight.severity === 'warning'
                  ? 'warning'
                  : 'info'
            }
          >
            {insight.detail}
          </Notice>
          {insight.action && <p>{insight.action}</p>}
        </Panel>
      ))}
    </Workspace>
  );
}
