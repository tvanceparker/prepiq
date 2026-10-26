import { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { ChevronDown, Layers3 } from 'lucide-react';
import { sidebarDataByTier } from '../routes/sidebarData';
import type { SidebarProps } from '../interfaces/components';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
import styles from './Shell.module.css';

export default function Sidebar({
  tier,
  onNavigate,
  navigationLabel = 'Main navigation',
}: SidebarProps) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const location = useLocation();
  const normalized = normalizeSubscriptionTier(tier);
  if (!normalized) return null;
  return (
    <div className={styles.sidebar}>
      <div className={styles.brand}>
        <span className={styles.brandMark}>
          <Layers3 aria-hidden="true" />
        </span>
        <div>
          <strong>PrepIQ</strong>
          <span>OPERATIONS</span>
        </div>
      </div>
      <nav aria-label={navigationLabel} className={styles.navigation}>
        {sidebarDataByTier[normalized]
          .filter(section => section.children.length)
          .map(section => {
            const active = section.children.some(child => location.pathname === child.path);
            const open = expanded[section.label] ?? active;
            const id = `nav-${navigationLabel}-${section.label}`.replace(/[^a-z0-9-]/gi, '-');
            return (
              <div key={section.label} className={styles.navSection}>
                <button
                  type="button"
                  className={styles.sectionButton}
                  aria-expanded={open}
                  aria-controls={id}
                  onClick={() => setExpanded(previous => ({ ...previous, [section.label]: !open }))}
                >
                  {section.label}
                  <ChevronDown
                    size={14}
                    aria-hidden="true"
                    className={open ? styles.rotated : ''}
                  />
                </button>
                {open && (
                  <ul id={id}>
                    {section.children.map(child => (
                      <li key={child.path}>
                        <NavLink
                          to={child.path}
                          onClick={onNavigate}
                          className={({ isActive }) =>
                            `${styles.navLink} ${isActive ? styles.active : ''}`
                          }
                        >
                          {child.name}
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
      </nav>
      <div className={styles.navFooter}>
        <span className={styles.statusDot} aria-hidden="true" />
        {normalized === 'full' ? 'Full workspace' : 'Basic workspace'}
      </div>
    </div>
  );
}
