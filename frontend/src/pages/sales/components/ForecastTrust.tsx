import React from 'react';
import { Badge, Notice, type FeedbackTone } from '../../../ui/controls';
import styles from '../Reports.module.css';
export default function ForecastTrust({ state }: { state: any }) {
  if (!state) return null;
  const tone: FeedbackTone =
    state.forecast_status === 'ready'
      ? 'info'
      : state.forecast_status === 'failed'
        ? 'error'
        : 'warning';
  const source = state.forecast_source_type === 'eod' ? 'EOD' : 'On-demand';
  const authority =
    state.forecast_authority === 'finalized_eod'
      ? 'Finalized EOD'
      : state.forecast_authority === 'on_demand_preview'
        ? 'On-demand Preview'
        : 'Unavailable';
  return (
    <Notice tone={tone}>
      <div className={styles.stack}>
        <strong>{state.forecast_status_message}</strong>
        <div className={styles.row}>
          <Badge>
            {source} · {state.forecast_status}
          </Badge>
          <Badge>{authority}</Badge>
          <Badge
            tone={
              state.forecast_usage_action === 'allow'
                ? 'success'
                : state.forecast_usage_action === 'review'
                  ? 'warning'
                  : 'error'
            }
          >
            Usage {String(state.forecast_usage_action || 'unavailable').toUpperCase()}
          </Badge>
        </div>
        <p>{state.forecast_usage_message}</p>
        <p className={styles.muted}>
          {state.forecast_run_date && `Forecast cycle date ${state.forecast_run_date}. `}
          {state.forecast_generated_at &&
            `${state.forecast_reused ? 'Reused' : 'Generated'} ${source} forecast finalized on ${new Date(state.forecast_generated_at).toLocaleString()}. `}
          {state.forecast_version && `Version ${state.forecast_version}. `}
          {state.forecast_confidence_score != null &&
            `${Math.round(state.forecast_confidence_score * 100)}% confidence`}
        </p>
      </div>
    </Notice>
  );
}
