import { Link } from 'react-router-dom';
import type { HintBoxProps } from '../interfaces/ui';
import { Panel, workspaceStyles as s } from '../ui/workspace';
export default function HintBox({ title, children, link }: HintBoxProps) {
  return (
    <Panel>
      <div className={s.stack}>
        {title && <h2>{title}</h2>}
        <div className={s.muted}>{children}</div>
        {link && <Link to={link.href}>{link.label}</Link>}
      </div>
    </Panel>
  );
}
