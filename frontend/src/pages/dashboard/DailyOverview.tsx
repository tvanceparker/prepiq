import { useContext, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  BarChart3,
  Download,
  PackageCheck,
  RefreshCw,
  TrendingUp,
  Upload,
} from 'lucide-react';
import { AuthContext } from '../../contexts/AuthContext';
import { useDailyOverview } from './hooks/useDailyOverview';
import { useDashboardActions } from './hooks/useDashboardActions';
import SalesUploadModal from './components/SalesUploadModal';
import { Badge, Button, Field, Notice } from '../../ui/controls';
import {
  EmptyState,
  Panel,
  Stat,
  Workspace,
  WorkspaceHeader,
  workspaceStyles as s,
} from '../../ui/workspace';
import type { ProDailyOverviewData } from '../../interfaces/proDailyOverview';

export default function DailyOverview() {
  const { tier } = useContext(AuthContext);
  const full = tier === 'full';
  const { data, loading, error, refresh, refreshing } = useDailyOverview(full);
  const actions = useDashboardActions();
  const [uploadOpen, setUploadOpen] = useState(false);
  const enhanced = data && 'inventory_summary' in data ? (data as ProDailyOverviewData) : null;
  const forecast = data?.forecasted_sales_today;
  const accuracy = data?.accuracy_yesterday?.accuracy_percent;
  const items = data?.top_5_items_today || [];
  const max = Math.max(...items.map(item => item.forecasted_quantity), 1);
  const links = full
    ? [
        [
          'Purchase orders',
          'Review drafts, pending deliveries and receipts.',
          '/inventory/purchase-orders',
        ],
        ['Inventory', 'Review stock levels and record physical counts.', '/inventory/table'],
        ['Prep schedule', 'Plan production from forecast demand.', '/prep/schedule'],
        ['Sales patterns', 'Explore the sales behind the forecast.', '/sales/patterns'],
      ]
    : [
        ['Enter sales', 'Record menu item quantities for the day.', '/dashboard/menu-item-entry'],
        ['Upcoming forecast', 'Plan around the next service.', '/sales/upcoming'],
        ['Forecast accuracy', 'Review observable forecast outcomes.', '/sales/forecast-accuracy'],
        ['Sales patterns', 'Explore daily and weekly trends.', '/sales/patterns'],
      ];
  return (
    <Workspace>
      <WorkspaceHeader
        eyebrow="Operations / Daily briefing"
        title="Daily overview"
        description="A clear view of expected demand and the work ahead."
        actions={
          <>
            <Badge>{full ? 'Full workspace' : 'Basic workspace'}</Badge>
            <Button
              onPress={() => {
                void refresh();
              }}
              pending={refreshing}
            >
              <RefreshCw aria-hidden="true" />
              {refreshing ? 'Refreshing…' : 'Refresh'}
            </Button>
          </>
        }
      />
      {loading ? (
        <Panel>
          <p role="status">Loading the daily briefing…</p>
        </Panel>
      ) : error ? (
        <Notice tone="error">
          The daily briefing could not be loaded.{' '}
          <Button
            onPress={() => {
              void refresh();
            }}
          >
            Retry briefing
          </Button>
        </Notice>
      ) : (
        <>
          <div className={s.stats}>
            <Stat
              label="Forecasted revenue"
              value={
                forecast
                  ? `$${forecast.forecasted_revenue.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                  : '—'
              }
              detail="Projected sales today"
              icon={<TrendingUp aria-hidden="true" />}
            />
            <Stat
              label="Forecasted menu items"
              value={forecast?.forecasted_quantity.toLocaleString() ?? '—'}
              detail="Units expected today"
              icon={<BarChart3 aria-hidden="true" />}
            />
            <Stat
              label="Yesterday’s accuracy"
              value={accuracy == null ? '—' : `${accuracy.toFixed(1)}%`}
              detail={data?.accuracy_yesterday?.note || 'No scored outcome available'}
            />
            <Stat
              label={full ? 'Stock needing attention' : 'Top forecasted items'}
              value={
                full
                  ? enhanced
                    ? enhanced.inventory_summary.critical_stock +
                      enhanced.inventory_summary.low_stock
                    : '—'
                  : items.length
              }
              detail={full ? 'Critical and low stock' : 'Items in today’s demand view'}
              icon={<PackageCheck aria-hidden="true" />}
            />
          </div>
          {!forecast && (
            <Notice>
              No forecast is available for today. Upload sales history and review the forecast when
              it becomes available.
            </Notice>
          )}
          <div className={s.grid}>
            <Panel
              title="Demand at a glance"
              description="Top forecasted menu items for today"
              flush
            >
              {items.length ? (
                <ol className={s.list}>
                  {items.map((item, index) => (
                    <li key={item.menu_item_id}>
                      <div className={s.between}>
                        <span>
                          <span className={s.muted}>{String(index + 1).padStart(2, '0')} / </span>
                          <strong>{item.name}</strong>
                        </span>
                        <span className={s.number}>
                          {item.forecasted_quantity.toLocaleString()} units
                        </span>
                      </div>
                      <div className={s.bar} aria-hidden="true">
                        <span
                          style={{
                            width: `${Math.max(0, Math.min(100, (item.forecasted_quantity / max) * 100))}%`,
                          }}
                        />
                      </div>
                    </li>
                  ))}
                </ol>
              ) : (
                <EmptyState title="No forecasted items">
                  Demand will appear when a forecast is available.
                </EmptyState>
              )}
            </Panel>
            <Panel title="Your next move" description="Jump into the daily workflow" flush>
              {links.map(([title, description, to]) => (
                <Link key={to} to={to} className={s.linkCard}>
                  <div>
                    <strong>{title}</strong>
                    <p className={s.muted}>{description}</p>
                  </div>
                  <ArrowUpRight aria-hidden="true" />
                </Link>
              ))}
            </Panel>
          </div>
          {enhanced && (
            <div className={s.grid}>
              <Panel title="Today’s deliveries" description="Expected purchase orders" flush>
                {enhanced.expected_deliveries_today?.length ? (
                  <ul className={s.list}>
                    {enhanced.expected_deliveries_today.map(order => (
                      <li key={order.order_id}>
                        <div className={s.between}>
                          <strong>{order.supplier_name}</strong>
                          <Badge>PO #{order.order_id}</Badge>
                        </div>
                        <p className={s.muted}>
                          {order.total_items} lines · {order.expected_delivery_date}
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="No deliveries expected" />
                )}
              </Panel>
              <Panel title="Prep on the board" description="Production planned for today" flush>
                {enhanced.prep_tasks_today?.length ? (
                  <ul className={s.list}>
                    {enhanced.prep_tasks_today.map(task => (
                      <li key={task.batch_recipe_id}>
                        <div className={s.between}>
                          <strong>{task.batch_recipe_name}</strong>
                          <Badge tone={task.status === 'completed' ? 'success' : undefined}>
                            {task.status.replace('_', ' ')}
                          </Badge>
                        </div>
                        <p className={s.muted}>
                          {task.completed_quantity} / {task.scheduled_quantity} completed
                        </p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <EmptyState title="No prep scheduled" />
                )}
              </Panel>
            </div>
          )}
        </>
      )}
      <Panel
        title="Sales history"
        description="Download a dated template or upload completed sales data."
      >
        <div className={s.between}>
          <Field
            label="Sales template date"
            type="date"
            value={actions.templateDate}
            max={actions.today}
            onChange={event => actions.setTemplateDate(event.target.value)}
          />
          <div className={s.actions}>
            <Button onPress={actions.downloadTemplate} pending={actions.downloading}>
              <Download aria-hidden="true" />
              {actions.downloading ? 'Downloading…' : 'Download template'}
            </Button>
            <Button
              variant="primary"
              onPress={() => {
                actions.reset();
                setUploadOpen(true);
              }}
            >
              <Upload aria-hidden="true" />
              Upload sales data
            </Button>
          </div>
        </div>
      </Panel>
      <SalesUploadModal
        isOpen={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUpload={actions.upload}
        onReset={actions.reset}
        result={actions.result}
        uploadError={actions.error}
        uploading={actions.uploading}
      />
    </Workspace>
  );
}
