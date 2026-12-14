import { Component, Suspense, type ReactNode } from 'react'
import { Status } from './components'

/** A rejected module can stay in the browser's module cache until a reload. */
export function LazyArea({ name, children }: { name: string; children: ReactNode }) {
  return <LoadBoundary name={name}>
    <Suspense fallback={<Status loading loadingText={'Loading ' + name + '…'} />}>{children}</Suspense>
  </LoadBoundary>
}

class LoadBoundary extends Component<{ name: string; children: ReactNode }> {
  state = { failed: false }

  static getDerivedStateFromError() { return { failed: true } }

  render() {
    if (!this.state.failed) return this.props.children
    return <div role="alert" className="status status-error">
      Unable to display this {this.props.name}. {this.props.name === 'chart' && 'Open Chart values below for the figures. '}
      You can continue using other views. Reloading clears this tab’s drafts.
      <button className="retry" type="button" onClick={() => {
        if (window.confirm('Reload the page and clear this tab’s unsaved drafts?')) window.location.reload()
      }}>Reload page</button>
    </div>
  }
}
