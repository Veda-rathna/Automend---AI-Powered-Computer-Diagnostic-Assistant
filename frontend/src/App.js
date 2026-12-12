import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Home from './pages/Home';
import DiagnosisPage from './pages/DiagnosisPage';
import HardwareProtection from './pages/HardwareProtection';
import ServiceCenters from './pages/ServiceCenters';
import CompatibilityChecker from './pages/CompatibilityChecker';
import About from './pages/About';
import NotFound from './pages/NotFound';
import ErrorBoundary from './components/ErrorBoundary';
import './App.css';

function App() {

  return (
    <Router>
      <Layout>
        <ErrorBoundary>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/diagnosis" element={<DiagnosisPage />} />
          <Route path="/hardware-protection" element={<HardwareProtection />} />
          <Route path="/service-centers" element={<ServiceCenters />} />
          <Route path="/compatibility-checker" element={<CompatibilityChecker />} />
          <Route path="/about" element={<About />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
        </ErrorBoundary>
      </Layout>
    </Router>
  );
}

export default App;
