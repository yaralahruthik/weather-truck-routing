import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Link, Outlet } from "@tanstack/react-router";

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Outlet,
  notFoundComponent: () => (
    <main className="grid min-h-dvh place-content-center gap-2 p-6 text-center">
      <h1 className="text-xl font-semibold">This page does not exist</h1>
      <Link to="/" className="underline">
        Plan a trip
      </Link>
    </main>
  ),
});
