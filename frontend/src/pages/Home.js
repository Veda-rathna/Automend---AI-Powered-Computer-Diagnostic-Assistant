import React from 'react';
import { Link } from 'react-router-dom';
import './Home.css';

const features = [
  {
    title: 'Guided diagnosis',
    description:
      'Describe the problem in your own words. AutoMend reads live CPU, memory, disk, network and display data and explains the likely cause.',
    link: '/diagnosis',
    cta: 'Start a diagnosis',
  },
  {
    title: 'Hardware or software',
    description:
      'Each result is classified, so you know whether a setting can fix it or the machine needs a technician, with an approximate repair cost.',
    link: '/diagnosis',
    cta: 'See how it works',
  },
  {
    title: 'Hardware protection',
    description:
      'Save an encrypted fingerprint of your components before a repair and check afterwards that nothing was replaced.',
    link: '/hardware-protection',
    cta: 'Create a fingerprint',
  },
  {
    title: 'Service centers',
    description:
      'Find authorised repair centers near you, filter by brand, and get directions or call in one click.',
    link: '/service-centers',
    cta: 'Find a center',
  },
  {
    title: 'Upgrade checker',
    description:
      'Scan your specifications and check whether a new part will fit, or get suggestions for your budget.',
    link: '/compatibility-checker',
    cta: 'Check an upgrade',
  },
];

const steps = [
  { title: 'Describe the issue', text: 'For example, "the screen flickers after waking from sleep".' },
  { title: 'System check', text: 'Telemetry relevant to the issue is collected on your PC.' },
  { title: 'Get a clear answer', text: 'Root cause, fix steps, and cost if a repair is needed.' },
];

const commonIssues = [
  'Slow performance',
  'Blue screen errors',
  'Screen flickering',
  'Overheating',
  'No sound',
  'Wi-Fi drops',
];

const Home = () => {
  return (
    <div className="home-page">
      <section className="home-hero">
        <div className="home-hero-text">
          <p className="home-eyebrow">PC diagnostics</p>
          <h1>Find out what's wrong with your PC, and how to fix it.</h1>
          <p className="home-lead">
            AutoMend checks your system, tells you whether the problem is hardware or software,
            and gives step-by-step fixes with an estimated repair cost.
          </p>
          <div className="home-actions">
            <Link to="/diagnosis" className="btn btn-primary">Start diagnosis</Link>
            <Link to="/service-centers" className="btn btn-secondary">Find a service center</Link>
          </div>
          <div className="home-issues">
            <span className="home-issues-label">Common issues:</span>
            {commonIssues.map((issue) => (
              <Link key={issue} to="/diagnosis" className="home-issue-chip">{issue}</Link>
            ))}
          </div>
        </div>

        {/* Static preview of a diagnosis result */}
        <div className="home-preview" aria-hidden="true">
          <div className="preview-header">
            <span className="preview-title">Diagnosis summary</span>
            <span className="preview-tag preview-tag-warning">Hardware</span>
          </div>
          <dl className="preview-list">
            <div><dt>Issue</dt><dd>Horizontal lines on laptop screen</dd></div>
            <div><dt>Likely cause</dt><dd>Display cable or LCD panel</dd></div>
            <div><dt>GPU temperature</dt><dd>48 °C (normal)</dd></div>
            <div><dt>Confidence</dt><dd>High</dd></div>
          </dl>
          <div className="preview-cost">
            <span>Estimated repair</span>
            <strong>₹7,000 – ₹35,000</strong>
          </div>
          <div className="preview-footer">
            <span className="preview-button">Find service centers</span>
            <span className="preview-button preview-button-ghost">Download report</span>
          </div>
        </div>
      </section>

      <section className="home-section">
        <h2>How it works</h2>
        <ol className="home-steps">
          {steps.map((step, index) => (
            <li key={step.title}>
              <span className="step-number">{index + 1}</span>
              <div>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section className="home-section">
        <h2>What you can do</h2>
        <div className="home-features">
          {features.map((feature) => (
            <Link key={feature.title} to={feature.link} className="feature-card">
              <h3>{feature.title}</h3>
              <p>{feature.description}</p>
              <span className="feature-link">{feature.cta} →</span>
            </Link>
          ))}
        </div>
      </section>

      <section className="home-cta">
        <div>
          <h2>Have a problem right now?</h2>
          <p>A diagnosis usually takes under a minute.</p>
        </div>
        <Link to="/diagnosis" className="btn btn-primary">Start diagnosis</Link>
      </section>
    </div>
  );
};

export default Home;
