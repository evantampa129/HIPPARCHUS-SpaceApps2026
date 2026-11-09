// HIPPARCHUS: a component that is fetched the first time it is drawn, with its own empty fallback, so the first screen loads less script.
import { ComponentType, Suspense, createElement, lazy } from "react";

// Wraps a dynamic import as a component that loads on first use and shows nothing while it loads.
export function lazyIn<T extends ComponentType<any>>(loader: () => Promise<{ default: T }>): T {
  const L = lazy(loader) as unknown as ComponentType<any>;
  const Wrapped = (props: any) => createElement(Suspense, { fallback: null }, createElement(L, props));
  return Wrapped as unknown as T;
}
