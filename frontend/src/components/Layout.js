import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { API_BASE_URL } from '../config';
import './Layout.css';

// Polls /api/health/ so users can see whether the backend (and which AI) is available
const BackendStatus = () => {
  const [health, setHealth] = useState({ state: 'checking' });

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/health/`);
        const data = await res.json();
        if (!cancelled) setHealth({ state: data.status === 'ok' ? 'online' : 'offline', data });
      } catch {
        if (!cancelled) setHealth({ state: 'offline' });
      }
    };
    check();
    const timer = setInterval(check, 30000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const chain = health.data?.llm?.fallback_chain;
  const label = {
    checking: 'Checking…',
    online: 'Backend online',
    offline: 'Backend offline',
  }[health.state];

  return (
    <div
      className={`backend-status ${health.state}`}
      title={chain ? `AI fallback chain: ${chain.join(' → ')}` : `Backend: ${API_BASE_URL}`}
    >
      <span className="status-dot" />
      <span className="status-text">{label}</span>
    </div>
  );
};

const NAV_ITEMS = [
  { to: '/', label: 'Home', end: true },
  { to: '/diagnosis', label: 'Diagnosis' },
  { to: '/hardware-protection', label: 'Hardware Protection' },
  { to: '/service-centers', label: 'Service Centers' },
  { to: '/compatibility-checker', label: 'Upgrade Checker' },
  { to: '/about', label: 'About' },
];

const Layout = ({ children }) => {
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  // Close the mobile menu after navigating
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <div className="layout">
      <header className={`top-nav ${menuOpen ? 'menu-open' : ''}`}>
        <NavLink to="/" className="nav-brand" aria-label="AutoMend home">
          <span className="nav-logo" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M14.5 5.5a4 4 0 00-5 5L4 16l4 4 5.5-5.5a4 4 0 005-5l-2.5 2.5-2.5-.5-.5-2.5 2.5-2.5z" />
            </svg>
          </span>
          <span className="nav-name">AutoMend</span>
        </NavLink>

        <nav id="main-nav" className="nav-links" aria-label="Main">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
            >
              <span className="nav-text">{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <BackendStatus />

        <button
          type="button"
          className="nav-toggle"
          aria-label={menuOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={menuOpen}
          aria-controls="main-nav"
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span />
          <span />
          <span />
        </button>
      </header>

      <main className="main-content">
        <div className="page-transition" key={location.pathname}>
          {children}
        </div>
      </main>
    </div>
  );
};

export default Layout;
