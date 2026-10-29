import type { PageHeaderProps } from '../interfaces/ui';
import { workspaceStyles as s } from '../ui/workspace';
export function PageHeader({
  title,
  eyebrow,
  description,
  icon,
  actions,
  className = '',
}: PageHeaderProps) {
  return (
    <header className={`${s.header} ${className}`}>
      <div className={s.headerText}>
        {eyebrow && <span className={s.eyebrow}>{eyebrow}</span>}
        <div className={s.row}>
          {icon && <span aria-hidden="true">{icon}</span>}
          <h1>{title}</h1>
        </div>
        {description && <div className={s.muted}>{description}</div>}
      </div>
      {actions && <div className={s.actions}>{actions}</div>}
    </header>
  );
}
