import { Link } from 'react-router-dom';
import { usePOSCallback } from './hooks/usePOSCallback';
import { Workspace, WorkspaceHeader, Panel } from '../../ui/workspace';
import { Notice } from '../../ui/controls';
export default function POSCallback() {
  const { status, message } = usePOSCallback();
  return (
    <Workspace>
      <WorkspaceHeader title="POS connection" eyebrow="Settings" />
      <Panel>
        <Notice tone={status === 'error' ? 'error' : status === 'success' ? 'success' : 'info'}>
          {message}
        </Notice>
        <p>
          <Link to="/settings/integrations">Return to integration settings</Link>
        </p>
      </Panel>
    </Workspace>
  );
}
