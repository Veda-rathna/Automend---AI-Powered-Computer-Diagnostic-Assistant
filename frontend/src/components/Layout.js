import React, { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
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
      {label}
    </div>
  );
};

const Layout = ({ children }) => {
  return (
    <div className="layout">
      <header className="top-nav">
        <div className="nav-brand">
          <h1><span className="nav-logo">A</span>AutoMend</h1>
        </div>
        
        <nav className="nav-links">
          <NavLink 
            to="/" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
            end
          >
            <span className="nav-text">Home</span>
          </NavLink>
          
          <NavLink 
            to="/diagnosis" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
          >
            <span className="nav-text">Diagnosis</span>
          </NavLink>
          
          <NavLink 
            to="/hardware-protection" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
          >
            <span className="nav-text">Hardware Protection</span>
          </NavLink>
          
          <NavLink 
            to="/service-centers" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
          >
            <span className="nav-text">Service Centers</span>
          </NavLink>
          
          <NavLink 
            to="/compatibility-checker" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
          >
            <span className="nav-text">Upgrade Checker</span>
          </NavLink>
          
          <NavLink 
            to="/about" 
            className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}
          >
            <span className="nav-text">About</span>
          </NavLink>
        </nav>

        <BackendStatus />
      </header>
      
      <main className="main-content">
        {children}
      </main>
    </div>
  );
};

export default Layout;
