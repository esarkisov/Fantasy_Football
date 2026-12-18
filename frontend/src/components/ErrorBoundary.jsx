import React from 'react';

function isChunkLoadError(err) {
  const msg = String(err?.message || err || '').toLowerCase();
  return (
    msg.includes('dynamically imported module') ||
    msg.includes('loading chunk') ||
    msg.includes('chunkloaderror') ||
    msg.includes('importing a module script failed')
  );
}

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidUpdate(prevProps) {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, error: null });
    }
  }

  handleReset = () => {
    if (isChunkLoadError(this.state.error)) {
      window.location.reload();
      return;
    }
    this.setState({ hasError: false, error: null });
    if (this.props.onReset) {
      this.props.onReset();
    }
  };

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const chunkErr = isChunkLoadError(this.state.error);
    const title = chunkErr
      ? 'A new version of the dashboard is live'
      : this.props.title || 'Something went wrong rendering this view';
    const message = chunkErr
      ? 'A cached page module expired after a fresh deploy. Reload to grab the latest version.'
      : this.state.error?.message || 'An unexpected display error occurred.';

    if (this.props.fullPage) {
      return (
        <div className="app-shell">
          <section className="card error-boundary-card">
            <h2>{title}</h2>
            <p className="manager-name">{message}</p>
            <div className="controls" style={{ marginTop: 12 }}>
              <button
                type="button"
                className="btn"
                onClick={() => window.location.reload()}
              >
                Reload Dashboard
              </button>
            </div>
          </section>
        </div>
      );
    }

    return (
      <section className="card error-boundary-card" role="alert">
        <h2>{title}</h2>
        <p className="manager-name">{message}</p>
        <div className="controls" style={{ marginTop: 12 }}>
          <button type="button" className="btn" onClick={this.handleReset}>
            {chunkErr ? 'Reload App' : 'Retry View'}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => window.location.reload()}
          >
            Hard Refresh
          </button>
        </div>
      </section>
    );
  }
}
