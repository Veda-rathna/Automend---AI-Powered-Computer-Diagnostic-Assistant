import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../components/Icon';
import useReveal from '../hooks/useReveal';
import './Home.css';

// Example results shown in the interactive preview (illustrative, not live data)
const SAMPLES = [
  {
    id: 'lines',
    label: 'Lines on screen',
    type: 'Hardware',
    cause: 'Display cable or LCD panel',
    metric: { name: 'GPU temperature', value: 48, unit: '°C', max: 100, note: 'normal' },
    confidence: 86,
    cost: '₹7,000 – ₹35,000',
    fix: 'Test with an external monitor, then visit a service center.',
  },
  {
    id: 'slow',
    label: 'PC is very slow',
    type: 'Software',
    cause: 'Startup apps and a full system drive',
    metric: { name: 'Disk usage', value: 94, unit: '%', max: 100, note: 'high' },
    confidence: 78,
    cost: 'Free – ₹2,500',
    fix: 'Disable startup apps and free up at least 15% of the C: drive.',
  },
  {
    id: 'heat',
    label: 'Overheating',
    type: 'Hardware',
    cause: 'Dust in fan and old thermal paste',
    metric: { name: 'CPU temperature', value: 92, unit: '°C', max: 105, note: 'too hot' },
    confidence: 81,
    cost: '₹1,500 – ₹9,000',
    fix: 'Clean the vents and fan; replace thermal paste if the PC is over 3 years old.',
  },
  {
    id: 'wifi',
    label: 'Wi-Fi keeps dropping',
    type: 'Software',
    cause: 'Outdated network driver and power saving',
    metric: { name: 'Packet loss', value: 18, unit: '%', max: 100, note: 'unstable' },
    confidence: 72,
    cost: 'Free',
    fix: 'Update the Wi-Fi driver and turn off "allow the computer to turn off this device".',
  },
];

const FEATURES = [
  { icon: 'chat', title: 'Guided diagnosis', text: 'Describe the problem in your own words. AutoMend reads the system data that matters for it and explains the cause.', link: '/diagnosis', cta: 'Start a diagnosis' },
  { icon: 'split', title: 'Hardware or software', text: 'Know whether a setting can fix it or the machine needs a technician, with an approximate repair cost in rupees.', link: '/diagnosis', cta: 'See an example' },
  { icon: 'shield', title: 'Hardware protection', text: 'Save an encrypted fingerprint of your parts before a repair and check afterwards that nothing was swapped.', link: '/hardware-protection', cta: 'Create a fingerprint' },
  { icon: 'pin', title: 'Service centers', text: 'Authorised repair centers near you on a map, with brand filter, call and directions.', link: '/service-centers', cta: 'Find a center' },
  { icon: 'chip', title: 'Upgrade checker', text: 'Scan your specs and check if a new part fits, or get upgrade ideas for your budget.', link: '/compatibility-checker', cta: 'Check an upgrade' },
];

const STEPS = [
  { title: 'Describe the issue', text: 'Type it the way you would tell a friend.' },
  { title: 'System check', text: 'AutoMend collects the relevant CPU, memory, disk, display and network data.' },
  { title: 'Clear answer', text: 'Cause, fix steps, and an estimated cost if a repair is needed.' },
];

const Home = () => {
  const [activeIndex, setActiveIndex] = useState(0);
  const [autoPlay, setAutoPlay] = useState(true);
  const sample = SAMPLES[activeIndex];

  useReveal();

  // Cycle through samples until the user picks one
  useEffect(() => {
    if (!autoPlay) return undefined;
    const timer = setInterval(() => setActiveIndex((i) => (i + 1) % SAMPLES.length), 4500);
    return () => clearInterval(timer);
  }, [autoPlay]);

  const choose = (index) => {
    setAutoPlay(false);
    setActiveIndex(index);
  };

  const metricPercent = Math.min(100, Math.round((sample.metric.value / sample.metric.max) * 100));

  return (
    <div className="home-page">
      <div className="home-bg" aria-hidden="true" />

      <section className="home-hero">
        <div className="home-hero-text">
          <p className="home-eyebrow" data-reveal>
            <span className="eyebrow-dot" /> PC diagnostics for everyone
          </p>
          <h1 data-reveal style={{ '--delay': '60ms' }}>
            Know what's wrong with your PC <span className="text-accent">before</span> you pay for a repair.
          </h1>
          <p className="home-lead" data-reveal style={{ '--delay': '120ms' }}>
            AutoMend checks your system, tells you if the problem is hardware or software,
            and gives step-by-step fixes with an estimated cost.
          </p>
          <div className="home-actions" data-reveal style={{ '--delay': '180ms' }}>
            <Link to="/diagnosis" className="btn btn-primary">
              Start diagnosis <Icon name="arrow" size={18} />
            </Link>
            <Link to="/service-centers" className="btn btn-secondary">Find a service center</Link>
          </div>

          <div className="symptom-picker" data-reveal style={{ '--delay': '240ms' }}>
            <span className="symptom-label">Try a symptom:</span>
            <div className="symptom-chips" role="tablist" aria-label="Example symptoms">
              {SAMPLES.map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  role="tab"
                  aria-selected={index === activeIndex}
                  className={`symptom-chip ${index === activeIndex ? 'active' : ''}`}
                  onClick={() => choose(index)}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Interactive preview: updates when a symptom is selected */}
        <div className="home-preview" data-reveal style={{ '--delay': '150ms' }}>
          <div className="preview-glow" aria-hidden="true" />
          <div className="preview-card" key={sample.id}>
            <div className="preview-header">
              <div>
                <span className="preview-kicker">Diagnosis</span>
                <span className="preview-title">{sample.label}</span>
              </div>
              <span className={`preview-tag ${sample.type === 'Hardware' ? 'tag-hw' : 'tag-sw'}`}>
                {sample.type}
              </span>
            </div>

            <div className="preview-row anim-in" style={{ '--i': 1 }}>
              <span>Likely cause</span>
              <strong>{sample.cause}</strong>
            </div>

            <div className="preview-metric anim-in" style={{ '--i': 2 }}>
              <div className="metric-head">
                <span>{sample.metric.name}</span>
                <strong>
                  {sample.metric.value}
                  {sample.metric.unit} <em>({sample.metric.note})</em>
                </strong>
              </div>
              <div className="metric-bar">
                <div
                  className={`metric-fill ${metricPercent > 85 ? 'hot' : ''}`}
                  style={{ '--w': `${metricPercent}%` }}
                />
              </div>
            </div>

            <div className="preview-row anim-in" style={{ '--i': 3 }}>
              <span>Confidence</span>
              <strong>{sample.confidence}%</strong>
            </div>

            <div className="preview-fix anim-in" style={{ '--i': 4 }}>
              <Icon name="wrench" size={16} />
              <span>{sample.fix}</span>
            </div>

            <div className="preview-cost anim-in" style={{ '--i': 5 }}>
              <span>Estimated cost</span>
              <strong>{sample.cost}</strong>
            </div>
          </div>
          <div className="preview-dots" aria-hidden="true">
            {SAMPLES.map((item, index) => (
              <span key={item.id} className={index === activeIndex ? 'on' : ''} />
            ))}
          </div>
        </div>
      </section>

      <section className="home-section">
        <h2 data-reveal>How it works</h2>
        <ol className="home-steps">
          {STEPS.map((step, index) => (
            <li key={step.title} data-reveal style={{ '--delay': `${index * 90}ms` }}>
              <span className="hm-step-number">{index + 1}</span>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="home-section">
        <h2 data-reveal>What you can do</h2>
        <div className="home-features">
          {FEATURES.map((feature, index) => (
            <Link
              key={feature.title}
              to={feature.link}
              className="hm-feature-card"
              data-reveal
              style={{ '--delay': `${index * 70}ms` }}
            >
              <span className="hm-feature-icon"><Icon name={feature.icon} size={22} /></span>
              <h3>{feature.title}</h3>
              <p>{feature.text}</p>
              <span className="hm-feature-link">
                {feature.cta} <Icon name="arrow" size={16} />
              </span>
            </Link>
          ))}
        </div>
      </section>

      <section className="home-cta" data-reveal>
        <div>
          <h2>Have a problem right now?</h2>
          <p>A diagnosis usually takes under a minute. No account needed.</p>
        </div>
        <Link to="/diagnosis" className="btn btn-primary">
          Start diagnosis <Icon name="arrow" size={18} />
        </Link>
      </section>
    </div>
  );
};

export default Home;
