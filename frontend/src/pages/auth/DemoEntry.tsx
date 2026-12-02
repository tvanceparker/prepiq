import { Link } from 'react-router-dom';
import useDemoEntry from './hooks/useDemoEntry';
import { Button, Notice } from '../../ui/controls';
import { workspaceStyles as s } from '../../ui/workspace';
import styles from './Login.module.css';

export default function DemoEntry() {
  const { pending, error, enter, requiresSwitch } = useDemoEntry();
  return (
    <main className={styles.page}>
      <section className={`${styles.card} ${s.stack}`} aria-labelledby="demo-title">
        <span className={s.eyebrow}>PrepIQ · Shared demo</span>
        <h1 id="demo-title">{requiresSwitch ? 'Enter the shared demo' : 'Opening the demo'}</h1>
        <p>
          Explore the Full Demo with other visitors. Everyone shares changes, and demo data resets
          daily. Signing out does not undo edits.
        </p>
        {requiresSwitch && (
          <p>You are already signed in. Entering the demo will sign out your current session.</p>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        {pending && <Notice>Connecting to the demo…</Notice>}
        {(requiresSwitch || error) && (
          <Button variant="primary" pending={pending} onPress={() => void enter()}>
            {requiresSwitch ? 'Switch to demo' : 'Try again'}
          </Button>
        )}
        <Link to="/login">Regular login</Link>
      </section>
    </main>
  );
}
