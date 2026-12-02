/** Lightweight path routing — no react-router dependency. */

export type AppRoute = "chat" | "documents" | "pdf-xcel";

export const ROUTES: Record<AppRoute, string> = {
  chat: "/",
  documents: "/documents",
  "pdf-xcel": "/pdf-xcel",
};

export function pathToRoute(pathname: string): AppRoute {
  const path = (pathname || "/").replace(/\/+$/, "") || "/";
  if (path === "/pdf-xcel" || path.startsWith("/pdf-xcel/")) return "pdf-xcel";
  if (path === "/documents" || path.startsWith("/documents/")) return "documents";
  return "chat";
}

export function navigate(route: AppRoute, replace = false): void {
  const path = ROUTES[route];
  if (window.location.pathname === path) return;
  if (replace) {
    window.history.replaceState({ route }, "", path);
  } else {
    window.history.pushState({ route }, "", path);
  }
}
