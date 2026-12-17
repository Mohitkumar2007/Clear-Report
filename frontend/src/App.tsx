import { useEffect, useState } from 'react';
import { Icon } from './Icon';
import { Workspace } from './Workspace';

type ServiceState = 'checking' | 'available' | 'unavailable';

export function App() {
  const [service, setService] = useState<ServiceState>('checking');
  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    fetch('/api/v1/health/live', { signal: controller.signal, cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error('Unavailable');
        const result = await response.json();
        if (result.phase !== 6 || !['mock','live'].includes(result.provider_mode) || result.synthetic_only !== true) {
          throw new Error('Unexpected service');
        }
        setService('available');
      })
      .catch(() => setService('unavailable'))
      .finally(() => clearTimeout(timeout));
    return () => { clearTimeout(timeout); controller.abort(); };
  }, []);

  return (
    <main className="app-root">
      <header className="app-header"><a className="brand" href="/" aria-label="ClearReport home"><span className="brand-mark"><Icon name="chart" size={22}/></span>Clear<span>Report</span></a><div className="header-right"><span className="demo-badge">SYNTHETIC DEMO</span><span className={`connection ${service}`} role="status"><i/>API: {service}</span></div></header>
      <Workspace />
      <footer className="app-footer"><Icon name="shield" size={14}/><span>Use synthetic data only. Report excerpts require professional review. No diagnosis or treatment advice.</span></footer>
    </main>
  );
}
