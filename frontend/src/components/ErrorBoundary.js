import React from 'react';

// Shows a friendly message instead of a blank page if a page crashes while rendering
class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error('UI error:', error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="page-fallback">
          <h2>Something went wrong on this page</h2>
          <p>{String(this.state.error.message || this.state.error)}</p>
          <button type="button" onClick={() => window.location.assign('/')}>Go to Home</button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default ErrorBoundary;
