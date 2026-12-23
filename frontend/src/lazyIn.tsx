import { Component, ComponentType, ReactNode, Suspense, lazy } from "react";

// A rejected module URL stays cached by the browser. A fresh document retries
// both the import and its dependencies, including a deployment's new URLs.
export function recoverPreload() {
  if (!navigator.onLine) return;
  try {
    const key = "hipparchus:preload-reloaded";
    if (sessionStorage.getItem(key)) return;
    sessionStorage.setItem(key, "1");
  } catch { return; } // Without storage we cannot guarantee a single reload.
  window.location.reload();
}

export class LoadBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (!this.state.failed) return this.props.children;
    return <div role="alert">
      <p>This section could not load. Check your connection and reload the page.</p>
      <button type="button" onClick={() => window.location.reload()}>Try again</button>
    </div>;
  }
}

export function lazyIn<T extends ComponentType<any>>(loader: () => Promise<{ default: T }>): T {
  const Section = lazy(loader) as ComponentType<any>;
  const Wrapped = (props: any) => (
    <LoadBoundary><Suspense fallback={null}><Section {...props} /></Suspense></LoadBoundary>
  );
  return Wrapped as unknown as T;
}
