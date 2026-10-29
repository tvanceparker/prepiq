import { useContext } from 'react';
import { Link, Navigate, Outlet } from 'react-router-dom';
import { LockKeyhole } from 'lucide-react';
import { AuthContext } from '../contexts/AuthContext';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
import { Workspace, WorkspaceHeader, Panel } from '../ui/workspace';
import { Notice } from '../ui/controls';
export default function TierGatedRoute({ requiredTiers }: { requiredTiers: string[] }) {
  const { user, tier, loading } = useContext(AuthContext);
  if (loading)
    return (
      <Workspace>
        <Notice>Loading account…</Notice>
      </Workspace>
    );
  if (!user) return <Navigate to="/login" replace />;
  const normalized = normalizeSubscriptionTier(tier);
  if (
    normalized &&
    requiredTiers.some(required => normalizeSubscriptionTier(required) === normalized)
  )
    return <Outlet />;
  return (
    <Workspace>
      <WorkspaceHeader title="Upgrade Required" />
      <Panel title="Subscription access">
        <LockKeyhole aria-hidden="true" />
        <p>This feature is available to {requiredTiers.join(' and ')} subscribers.</p>
        <p>Your current tier: {tier || 'Unknown'}</p>
        <Link to="/admin/tenant-info">View Subscription</Link>
      </Panel>
    </Workspace>
  );
}
