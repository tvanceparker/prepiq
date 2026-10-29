import reportStyles from '../sales/Reports.module.css';
import { Button, Badge, Notice } from '../../ui/controls';
import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { fetchLatestEodSummary } from '../../api/eod';
import { PageHeader } from '../../components/PageHeader';
import type { EodRunSummary } from '../../interfaces/eod';
const formatStageLabel = (stage: string) => stage.replace(/_/g, ' ');
const formatAuthorityLabel = (authority: EodRunSummary['forecast']['forecast_authority']) => {
  if (authority === 'finalized_eod') return 'Finalized EOD';
  if (authority === 'on_demand_preview') return 'On-demand Preview';
  return 'Unavailable';
};
export default function EodSummary(): JSX.Element {
  const navigate = useNavigate();
  const { data, isLoading, error, refetch } = useQuery<EodRunSummary>({
    queryKey: ['latest-eod-summary'],
    queryFn: fetchLatestEodSummary,
  });
  return (
    <div className={reportStyles.stack}>
      <PageHeader title="EOD Detail" />

      <section className={reportStyles.panel}>
        <div className={reportStyles.stack}>
          <div className={reportStyles.stack}>
            <span className={reportStyles.eyebrow}>EOD Deep Dive</span>
            <h2 className={reportStyles.text}>
              Trace the run, understand the failure points, and move directly into repair.
            </h2>
            <p className={reportStyles.text}>
              This view keeps forecast trust, stage completion, warnings, and repair targets in one
              place so operators can move from summary to action without guessing.
            </p>
          </div>

          <div className={reportStyles.row}>
            <section className={reportStyles.panel}>
              <span className={reportStyles.eyebrow}>Run Status</span>
              <strong className={reportStyles.text}>{data?.status?.toUpperCase() ?? '...'}</strong>
            </section>
            <section className={reportStyles.panel}>
              <span className={reportStyles.eyebrow}>Open Review</span>
              <strong className={reportStyles.text}>
                {data?.counts.open_discrepancy_count ?? '—'}
              </strong>
            </section>
          </div>
        </div>

        <div className={reportStyles.stack}>
          <Button onPress={() => navigate('/dashboard/alerts')} variant={'secondary'}>
            Back To Alerts
          </Button>
          <Button onPress={() => navigate('/inventory/table')} variant={'primary'}>
            Open Inventory Review
          </Button>
        </div>
      </section>

      {isLoading && (
        <section className={reportStyles.panel}>
          <p role="status" className={reportStyles.muted}>
            Loading…
          </p>
        </section>
      )}

      {error && (
        <section className={reportStyles.panel}>
          <Notice tone="error">
            Failed to load EOD summary. <Button onPress={() => refetch()}>Retry</Button>
          </Notice>
        </section>
      )}

      {data && (
        <div className={reportStyles.stack}>
          <section className={reportStyles.panel}>
            <div className={reportStyles.stack}>
              <div className={reportStyles.stack}>
                <span className={reportStyles.eyebrow}>Latest Run</span>
                <strong className={reportStyles.text}>{data.status_message}</strong>
                <p className={reportStyles.muted}>Run date {data.run_date}</p>
                <p className={reportStyles.muted}>
                  Started {data.started_at ? new Date(data.started_at).toLocaleString() : 'n/a'}
                  {' · '}
                  Finished {data.finished_at ? new Date(data.finished_at).toLocaleString() : 'n/a'}
                </p>
              </div>

              <div className={reportStyles.row}>
                <Badge>{data.status.toUpperCase()}</Badge>
                <Badge>{data.is_historical ? 'Historical Review' : 'Latest Finalized Run'}</Badge>
                <Badge>{`Forecast ${data.forecast.forecast_status.toUpperCase()}`}</Badge>
                <Badge>{`${data.counts.sales_usage_log_count} sales deductions`}</Badge>
                <Badge>{`${data.counts.purchase_order_suggestion_count} suggestions`}</Badge>
                <Badge>{`${data.counts.purchase_orders_created} draft POs`}</Badge>
                <Badge>{`${data.counts.open_discrepancy_count} open reviews`}</Badge>
              </div>
            </div>
          </section>

          <section className={reportStyles.panel}>
            <h2 className={reportStyles.text}>What To Do Next</h2>
            <p className={reportStyles.text}>{data.guidance.headline}</p>
            <div className={reportStyles.stack}>
              {data.guidance.steps.map(step => (
                <p key={step} className={reportStyles.muted}>
                  • {step}
                </p>
              ))}
            </div>
          </section>

          <section className={reportStyles.panel}>
            <h2 className={reportStyles.text}>Forecast Trust</h2>
            <div className={reportStyles.row}>
              <Badge>
                {data.is_historical ? 'Historical Business Date' : 'Current Planning Context'}
              </Badge>
              <Badge>{formatAuthorityLabel(data.forecast.forecast_authority)}</Badge>
              <Badge>{`Forecast ${data.forecast.forecast_usage_action.toUpperCase()}`}</Badge>
              <Badge>{`Reorder ${data.downstream.reorder_action.toUpperCase()}`}</Badge>
              <Badge>{`Draft POs ${data.downstream.purchase_orders_action.toUpperCase()}`}</Badge>
            </div>
            <p className={reportStyles.text}>{data.forecast.forecast_status_message}</p>
            <p className={reportStyles.muted}>{data.forecast.forecast_usage_message}</p>
            <p className={reportStyles.muted}>{data.downstream.message}</p>
            <p className={reportStyles.muted}>
              Generated{' '}
              {data.forecast.forecast_generated_at
                ? new Date(data.forecast.forecast_generated_at).toLocaleString()
                : 'n/a'}
            </p>
          </section>

          <section className={reportStyles.panel}>
            <h2 className={reportStyles.text}>Stage Status</h2>
            <div className={reportStyles.stack}>
              {data.stages.map(stage => (
                <div key={stage.stage} className={reportStyles.stack}>
                  <p className={reportStyles.text}>{formatStageLabel(stage.stage)}</p>
                  <p className={reportStyles.text}>
                    {stage.completed ? 'Completed' : 'Pending'}
                    {stage.duration_ms != null ? ` · ${Math.round(stage.duration_ms / 1000)}s` : ''}
                  </p>
                </div>
              ))}
            </div>
          </section>

          <section className={reportStyles.panel}>
            <h2 className={reportStyles.text}>Errors And Warnings</h2>
            {data.errors.length === 0 ? (
              <p className={reportStyles.muted}>No recorded EOD errors for this run.</p>
            ) : (
              <div className={reportStyles.stack}>
                {data.errors.map(errorItem => (
                  <div
                    key={`${errorItem.stage}-${errorItem.ts ?? errorItem.message}`}
                    className={reportStyles.stack}
                  >
                    <p className={reportStyles.text}>{formatStageLabel(errorItem.stage)}</p>
                    <p className={reportStyles.text}>{errorItem.message}</p>
                    {errorItem.ts && (
                      <p className={reportStyles.muted}>
                        {new Date(errorItem.ts).toLocaleString()}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className={reportStyles.panel}>
            <h2 className={reportStyles.text}>Repair Targets</h2>
            {data.repair_targets.length === 0 ? (
              <p className={reportStyles.muted}>No open inventory repair targets for this run.</p>
            ) : (
              <div className={reportStyles.stack}>
                {data.repair_targets.map(target => (
                  <div
                    key={`${target.alert_id ?? 'no-alert'}-${target.ingredient_id ?? target.batch_recipe_id ?? target.item_name}`}
                    className={reportStyles.stack}
                  >
                    <div className={reportStyles.stack}>
                      <p className={reportStyles.text}>{target.item_name || 'Inventory item'}</p>
                      <p className={reportStyles.muted}>{target.message}</p>
                      <p className={reportStyles.muted}>
                        Shortfall {target.shortfall_quantity} {target.unit || ''}
                      </p>
                    </div>
                    <Button
                      onPress={() =>
                        navigate('/inventory/table', {
                          state: {
                            focusReview: {
                              alertId: target.alert_id,
                              ingredientId: target.ingredient_id,
                              batchRecipeId: target.batch_recipe_id,
                            },
                          },
                        })
                      }
                      variant={'secondary'}
                    >
                      Review In Inventory
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
