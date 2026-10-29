import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import useAlertsFeed from '../hooks/useAlertsFeed';
import useMediaQuery from '../hooks/useMediaQuery';
import AlertsFeedTableBasic from './AlertsFeedTableBasic';
import { fetchLatestEodSummary } from '../../../api/eod';
import type { EodRunSummary } from '../../../interfaces/eod';
import { Workspace, WorkspaceHeader, Panel, Stat } from '../../../ui/workspace';
import { Badge, Button, Field, Notice, Toast, type FeedbackTone } from '../../../ui/controls';
import styles from '../../sales/Reports.module.css';
type FeedFilter = 'all' | 'priority' | 'inventory' | 'data' | 'unacknowledged' | 'fixable';
const priority = (alert: any) =>
  ['MissingSalesData', 'Inventory:DeductionFailed', 'prep_incomplete'].includes(alert.alert_type) ||
  ['urgent', 'error'].includes(alert.severity);
export default function AlertsFeedBasic() {
  const navigate = useNavigate();
  const mobile = useMediaQuery('(max-width: 768px)');
  const [viewAll, setViewAll] = useState(false);
  const [cards, setCards] = useState(false);
  const [filter, setFilter] = useState<FeedFilter>('priority');
  const [search, setSearch] = useState('');
  const [notification, setNotification] = useState<{
    message: string;
    tone: FeedbackTone;
  } | null>(null);
  const [eod, setEod] = useState<EodRunSummary | null>(null);
  const {
    alerts,
    loading,
    error,
    loadMore,
    acknowledge,
    resolve,
    fix,
    isFixable,
    hasMore,
    setFeedMode,
  } = useAlertsFeed();
  useEffect(() => {
    setFeedMode(viewAll ? 'all' : 'active');
  }, [viewAll, setFeedMode]);
  useEffect(() => {
    if (mobile) setCards(true);
  }, [mobile]);
  useEffect(() => {
    let active = true;
    fetchLatestEodSummary()
      .then(data => {
        if (active) setEod(data);
      })
      .catch(() => {
        if (active) setEod(null);
      });
    return () => {
      active = false;
    };
  }, []);
  const review = (target: any) =>
    navigate('/inventory/table', {
      state: {
        focusReview: {
          alertId: target.alert_id ?? null,
          ingredientId: target.ingredient_id ?? target.meta?.ingredient_id ?? null,
          batchRecipeId: target.batch_recipe_id ?? target.meta?.batch_recipe_id ?? null,
        },
      },
    });
  const act = async (operation: () => Promise<unknown>, success: string, failure: string) => {
    try {
      await operation();
      setNotification({
        message: success,
        tone: 'success',
      });
      return true;
    } catch {
      setNotification({
        message: failure,
        tone: 'error',
      });
      return false;
    }
  };
  const repair = async (alert: any, raw: string) => {
    const quantity = Number(raw);
    let payload: any;
    if (!raw.trim()) return false;
    if (alert.alert_type === 'DataQuality:MissingChannel')
      payload = {
        sales_channel: raw.trim(),
      };
    else if (!Number.isFinite(quantity) || quantity < 0) return false;
    else if (alert.alert_type === 'Inventory:DeductionFailed')
      payload = {
        target_quantity_on_hand: quantity,
      };
    else if (Number.isInteger(quantity))
      payload = {
        quantity_sold: quantity,
      };
    else return false;
    return act(
      () => fix(alert.alert_id, payload),
      'Alert fixed successfully',
      'Failed to fix alert'
    );
  };
  const counts = {
    all: alerts.length,
    priority: alerts.filter(priority).length,
    inventory: alerts.filter(a => a.alert_type.startsWith('Inventory:')).length,
    data: alerts.filter(a => a.alert_type.startsWith('DataQuality:')).length,
    unacknowledged: alerts.filter(a => !a.is_acknowledged).length,
    fixable: alerts.filter(isFixable).length,
  };
  const filtered = useMemo(
    () =>
      alerts
        .filter(
          alert =>
            (filter === 'all' ||
              (filter === 'priority' && priority(alert)) ||
              (filter === 'inventory' && alert.alert_type.startsWith('Inventory:')) ||
              (filter === 'data' && alert.alert_type.startsWith('DataQuality:')) ||
              (filter === 'unacknowledged' && !alert.is_acknowledged) ||
              (filter === 'fixable' && isFixable(alert))) &&
            [
              alert.alert_type,
              alert.title,
              alert.message,
              alert.role,
              alert.employee_id,
              JSON.stringify(alert.meta || {}),
            ]
              .join(' ')
              .toLowerCase()
              .includes(search.toLowerCase())
        )
        .sort(
          (a, b) =>
            Number(priority(b)) - Number(priority(a)) ||
            Number(isFixable(b)) - Number(isFixable(a)) ||
            Number(a.is_acknowledged) - Number(b.is_acknowledged) ||
            new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
        ),
    [alerts, filter, isFixable, search]
  );
  const sections = [
    ['Trust Blockers', (a: any) => priority(a)],
    ['Fix Now', (a: any) => isFixable(a)],
    ['Inventory Watch', (a: any) => a.alert_type.startsWith('Inventory:')],
    ['Data Quality', (a: any) => a.alert_type.startsWith('DataQuality:')],
    ['Operations', () => true],
  ] as const;
  const used = new Set<string | number>();
  const grouped = sections
    .map(([title, predicate]) => ({
      title,
      alerts: filtered.filter(alert => {
        if (used.has(alert.alert_id) || !predicate(alert)) return false;
        used.add(alert.alert_id);
        return true;
      }),
    }))
    .filter(section => section.alerts.length);
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Operator queue"
        title="Alerts & Issues Feed"
        description="Review trust blockers, correct records and reconcile inventory."
        actions={
          <>
            <Button aria-pressed={viewAll} onPress={() => setViewAll(!viewAll)}>
              {viewAll ? 'Showing all alerts' : 'Showing active alerts'}
            </Button>
            <Button aria-pressed={cards} onPress={() => setCards(!cards)}>
              {cards ? 'Table view' : 'Card view'}
            </Button>
          </>
        }
      />
      <div className={styles.grid}>
        <Stat label="Loaded alerts" value={counts.all} />
        <Stat label="Trust blockers" value={counts.priority} />
        <Stat label="Fix now" value={counts.fixable} />
        <Stat label="Needs acknowledgement" value={counts.unacknowledged} />
      </div>
      {eod && (
        <Panel
          title="Latest EOD Run"
          description={`Run date ${eod.run_date}`}
          actions={
            <Button onPress={() => navigate('/dashboard/eod-summary')}>View EOD Detail</Button>
          }
        >
          <strong>{eod.status_message}</strong>
          <div className={styles.row}>
            <Badge>{eod.status.toUpperCase()}</Badge>
            <Badge>{eod.is_historical ? 'Historical Review' : 'Latest Finalized Run'}</Badge>
            <Badge>Forecast {eod.forecast.forecast_status}</Badge>
            <Badge>{eod.counts.open_discrepancy_count} open reviews</Badge>
            <Badge>{eod.counts.purchase_order_suggestion_count} suggestions</Badge>
            <Badge>{eod.counts.purchase_orders_created} draft POs</Badge>
          </div>
          <p>{eod.forecast.forecast_status_message}</p>
          <p>{eod.forecast.forecast_usage_message}</p>
          <p>{eod.downstream.message}</p>
          <strong>{eod.guidance.headline}</strong>
          <ul>
            {eod.guidance.steps.map(step => (
              <li key={step}>{step}</li>
            ))}
          </ul>
          <details className={styles.disclosure}>
            <summary>Run stages and errors</summary>
            <ul>
              {eod.stages.map(stage => (
                <li key={stage.stage}>
                  {stage.stage.replace(/_/g, ' ')}: {stage.completed ? 'Completed' : 'Pending'}
                  {stage.duration_ms != null ? ` · ${Math.round(stage.duration_ms / 1000)}s` : ''}
                </li>
              ))}
              {eod.errors.map((failure, index) => (
                <li key={index}>
                  {failure.stage}: {failure.message}
                </li>
              ))}
            </ul>
          </details>
          {eod.repair_targets.map((target, index) => (
            <div className={styles.row} key={index}>
              <span>
                {target.item_name}: {target.message}
              </span>
              <Button onPress={() => review(target)}>Review In Inventory</Button>
            </div>
          ))}
        </Panel>
      )}
      <Panel title="Queue filters">
        <div className={styles.row}>
          {(
            [
              ['priority', 'Trust Blockers'],
              ['inventory', 'Inventory'],
              ['data', 'Data Quality'],
              ['unacknowledged', 'Needs Ack'],
              ['fixable', 'Fix Now'],
              ['all', 'All Visible'],
            ] as Array<[FeedFilter, string]>
          ).map(([key, label]) => (
            <Button
              size="small"
              key={key}
              aria-pressed={filter === key}
              onPress={() => setFilter(key)}
            >
              {label} · {counts[key]}
            </Button>
          ))}
        </div>
        <Field
          label="Search queue"
          type="search"
          value={search}
          onChange={event => setSearch(event.target.value)}
        />
      </Panel>
      {error && <Notice tone="error">{error}</Notice>}
      {loading && <Notice live>Loading alerts…</Notice>}
      {!filtered.length && !loading && <Notice>No alerts match the current filters.</Notice>}
      {grouped.map(section => (
        <Panel title={section.title} key={section.title}>
          <AlertsFeedTableBasic
            alerts={section.alerts}
            loading={loading}
            isCardView={cards}
            isFixable={isFixable}
            onFixSubmit={repair}
            onReviewInInventory={review}
            onAcknowledge={id =>
              act(() => acknowledge(id), 'Alert acknowledged', 'Failed to acknowledge alert')
            }
            onResolve={id => act(() => resolve(id), 'Alert resolved', 'Failed to resolve alert')}
          />
        </Panel>
      ))}
      {hasMore && (
        <Button onPress={loadMore} isDisabled={loading}>
          Load more alerts
        </Button>
      )}
      {notification && (
        <Toast
          message={notification.message}
          tone={notification.tone}
          onClose={() => setNotification(null)}
        />
      )}
    </Workspace>
  );
}
