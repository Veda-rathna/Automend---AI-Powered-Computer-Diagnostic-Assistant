import React from 'react';
import { Link } from 'react-router-dom';
import './About.css';

const About = () => {
  const features = [
    {
      title: "AI-Powered Diagnostics",
      description: "A language model (Google Gemini or a local LLaMA) reads your description and system data and explains the likely cause."
    },
    {
      title: "System Telemetry",
      description: "Collects CPU, GPU, memory, storage, network and display data that is relevant to the problem you describe."
    },
    {
      title: "Offline Mode",
      description: "If no AI service is available, a built-in rule engine still gives troubleshooting steps for common issues."
    },
    {
      title: "Interactive Chat",
      description: "Describe the problem in your own words. Conversations are saved so you can come back to them."
    },
    {
      title: "Hardware Protection",
      description: "An encrypted fingerprint of your components lets you check that nothing was swapped during a repair."
    },
    {
      title: "Detailed Reports",
      description: "Download each diagnosis as a JSON report, including the system data it was based on."
    }
  ];

  const techStack = {
    frontend: ["React", "React Router", "Leaflet", "CSS"],
    backend: ["Django", "Django REST Framework", "AutoGen", "Python"],
    ai: ["Google Gemini", "Local LLaMA (optional)", "Offline rule engine", "AutoGen (optional)"],
    infrastructure: ["SQLite", "REST API", "psutil / WMI", "Leaflet maps"]
  };

  return (
    <div className="about-page">
      {/* Hero Section */}
      <div className="about-hero">
        <h1>About AutoMend</h1>
        <p className="about-subtitle">
          AutoMend helps you understand PC problems before you pay for a repair.
        </p>
      </div>

      {/* Main Content */}
      <div className="about-content">
        {/* Mission Section */}
        <div className="about-section">
          <h2>Why we built it</h2>
          <p>
            Many PC problems, such as a slow system, a driver crash or a full disk, can be fixed at
            home in a few minutes. Others really do need a technician. AutoMend reads your system
            data, tells you which case you are in, and gives clear next steps. If a repair is needed,
            it shows an approximate cost and the nearest service centers.
          </p>
        </div>

        {/* How It Works */}
        <div className="about-section">
          <h2>How It Works</h2>
          <div className="features-list">
            <div className="feature-item">
              <div className="feature-bullet">1</div>
              <div>
                <strong>Describe Your Issue</strong>
                <br />
                Simply type what's wrong with your PC in natural language - no technical jargon required.
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-bullet">2</div>
              <div>
                <strong>AI Analysis</strong>
                <br />
                Our multi-agent AI system analyzes your symptoms, cross-references with known issues, and identifies potential causes.
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-bullet">3</div>
              <div>
                <strong>Real-Time Monitoring</strong>
                <br />
                If needed, we monitor your hardware in real-time to gather telemetry data and pinpoint the exact problem.
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-bullet">4</div>
              <div>
                <strong>Get Solutions</strong>
                <br />
                Receive step-by-step solutions, troubleshooting guides, and recommendations tailored to your specific issue.
              </div>
            </div>
          </div>
        </div>

        {/* Key Features */}
        <div className="about-section">
          <h2>Key Features</h2>
          <div className="features-grid">
            {features.map((feature, index) => (
              <div key={index} className="feature-card">
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Technology Stack */}
        <div className="about-section">
          <h2>Technology Stack</h2>
          <div className="tech-stack">
            <div className="tech-category">
              <h4>Frontend</h4>
              <ul>
                {techStack.frontend.map((tech, idx) => (
                  <li key={idx}>{tech}</li>
                ))}
              </ul>
            </div>
            <div className="tech-category">
              <h4>Backend</h4>
              <ul>
                {techStack.backend.map((tech, idx) => (
                  <li key={idx}>{tech}</li>
                ))}
              </ul>
            </div>
            <div className="tech-category">
              <h4>AI & Machine Learning</h4>
              <ul>
                {techStack.ai.map((tech, idx) => (
                  <li key={idx}>{tech}</li>
                ))}
              </ul>
            </div>
            <div className="tech-category">
              <h4>Infrastructure</h4>
              <ul>
                {techStack.infrastructure.map((tech, idx) => (
                  <li key={idx}>{tech}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>

        {/* Why Choose Us */}
        <div className="about-section">
          <h2>Principles</h2>
          <div className="benefits-grid">
            <div className="benefit-card">
              <h3>Runs on your PC</h3>
              <p>
                The backend runs locally, so system data is collected on your own machine.
              </p>
            </div>
            <div className="benefit-card">
              <h3>Honest answers</h3>
              <p>
                Every result says whether it came from Gemini, a local model or the offline engine.
              </p>
            </div>
            <div className="benefit-card">
              <h3>Private by choice</h3>
              <p>
                Use a local LLaMA model if you don't want system data sent to a cloud service.
              </p>
            </div>
            <div className="benefit-card">
              <h3>Clear costs</h3>
              <p>
                Repair estimates are shown in rupees, so you know what to expect before visiting a shop.
              </p>
            </div>
          </div>
        </div>

        {/* Call to Action */}
        <div className="about-section cta-section">
          <div className="cta-content">
            <h2>Have a problem right now?</h2>
            <p>
              Start a diagnosis. No account is needed.
            </p>
            <div className="cta-buttons">
              <Link to="/diagnosis" className="cta-button primary">
                Start diagnosis
              </Link>
              <Link to="/hardware-protection" className="cta-button secondary">
                Hardware protection
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Footer */}
      <div className="about-footer">
        <p className="version">AutoMend · Version 2.2.0 · MIT License</p>
      </div>
    </div>
  );
};

export default About;
