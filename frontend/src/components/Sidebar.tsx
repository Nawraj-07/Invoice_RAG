import type { ReactNode } from "react";

import type { AppRoute } from "../routing";

type Props = {
  collapsed: boolean;
  mobileOpen: boolean;
  activeRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
};

function NavIcon({
  children,
  title,
}: {
  children: ReactNode;
  title: string;
}) {
  return (
    <svg
      className="nav-icon"
      viewBox="0 0 24 24"
      width="18"
      height="18"
      aria-hidden="true"
      focusable="false"
    >
      <title>{title}</title>
      {children}
    </svg>
  );
}

/** Slim app nav for real routes only — portal chrome lives in the client portal. */
export function Sidebar({
  collapsed,
  mobileOpen,
  activeRoute,
  onNavigate,
  onToggleCollapse,
  onCloseMobile,
}: Props) {
  function go(route: AppRoute) {
    onNavigate(route);
    onCloseMobile();
  }

  return (
    <>
      {mobileOpen ? (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close sidebar"
          onClick={onCloseMobile}
        />
      ) : null}

      <aside
        className={[
          "sidebar",
          "sidebar--app",
          collapsed ? "sidebar--collapsed" : "",
          mobileOpen ? "sidebar--mobile-open" : "",
        ]
          .filter(Boolean)
          .join(" ")}
      >
        <div className="sidebar-header">
          <div className="sidebar-top">
            {!collapsed ? (
              <div className="sidebar-brand">CA Agent</div>
            ) : (
              <div className="sidebar-brand sidebar-brand--mini">CA</div>
            )}
            <button
              type="button"
              className="icon-btn"
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              onClick={onToggleCollapse}
            >
              {collapsed ? "»" : "«"}
            </button>
          </div>

          <nav className="sidebar-nav" aria-label="Primary">
            <button
              type="button"
              className={[
                "sidebar-nav-item",
                activeRoute === "chat" ? "sidebar-nav-item--active" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={() => go("chat")}
              title="Chatbot"
            >
              <NavIcon title="Chatbot">
                <path
                  fill="currentColor"
                  d="M4 4h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H8l-4 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z"
                />
              </NavIcon>
              {!collapsed ? <span>Chatbot</span> : null}
            </button>
            <button
              type="button"
              className={[
                "sidebar-nav-item",
                activeRoute === "documents" ? "sidebar-nav-item--active" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={() => go("documents")}
              title="Documents"
            >
              <NavIcon title="Documents">
                <path
                  fill="currentColor"
                  d="M6 2h9l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm8 1.5V8h4.5L14 3.5z"
                />
              </NavIcon>
              {!collapsed ? <span>Documents</span> : null}
            </button>
            <button
              type="button"
              className={[
                "sidebar-nav-item",
                activeRoute === "pdf-xcel" ? "sidebar-nav-item--active" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={() => go("pdf-xcel")}
              title="PDF-Xcel"
              data-testid="nav-pdf-xcel"
            >
              <NavIcon title="PDF-Xcel">
                <path
                  fill="currentColor"
                  d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm1 7V3.5L18.5 9H15zM8 13h8v2H8v-2zm0 4h5v2H8v-2z"
                />
              </NavIcon>
              {!collapsed ? <span>PDF-Xcel</span> : null}
            </button>
          </nav>
        </div>

        <div className="sidebar-bottom">
          {!collapsed ? (
            <p className="sidebar-footnote">
              Chat, documents, and PDF→Excel — same features, updated chat UI.
            </p>
          ) : null}
        </div>
      </aside>
    </>
  );
}
