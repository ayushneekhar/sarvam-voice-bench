import { Component, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'

/** Shows a way back instead of a blank page. Opening another page clears the error. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  reset = () => this.setState({ failed: false })
  componentDidMount() {
    window.addEventListener('hashchange', this.reset)
  }
  componentWillUnmount() {
    window.removeEventListener('hashchange', this.reset)
  }
  render() {
    if (!this.state.failed) return this.props.children
    return <section role="alert" className="panel crash">
      <h1>This page could not be shown</h1>
      <p className="muted">Something went wrong in the app. Saved findings and recordings are not affected.</p>
      <div className="flex gap-3 flex-wrap">
        <button className="film" onClick={() => location.reload()}><RefreshCw/>Reload</button>
        <a className="secondary compact" href="#/" onClick={this.reset}>All findings</a>
      </div>
    </section>
  }
}
