// HIPPARCHUS: a component that is fetched the first time it is drawn, with its own empty fallback, so the first screen loads less script (Lighthouse, 2026-12-17).
import { ComponentType, Suspense, createElement, lazy } from "react";

export function lazyIn<T extends ComponentType<any>>(loader: () => Promise<{ default: T }>): T {
  const L = lazy(loader) as unknown as ComponentType<any>;
  const Wrapped = (props: any) => createElement(Suspense, { fallback: null }, createElement(L, props));
  return Wrapped as unknown as T;
}
