import type { Conversation } from "../types";

type Props = {
  conversations: Conversation[];
  activeId: string | null;
  collapsed: boolean;
  mobileOpen: boolean;
  onNewChat: () => void;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
};

export function Sidebar({
  conversations,
  activeId,
  collapsed,
  mobileOpen,
  onNewChat,
  onSelect,
  onDelete,
  onToggleCollapse,
  onCloseMobile,
}: Props) {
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

          <button type="button" className="new-chat-btn" onClick={onNewChat}>
            <span className="plus">+</span>
            {!collapsed ? <span>New chat</span> : null}
          </button>
        </div>

        {!collapsed ? (
          <div className="sidebar-history">
            <div className="sidebar-heading">History</div>
            {conversations.length === 0 ? (
              <p className="sidebar-empty">No conversations yet</p>
            ) : (
              <ul className="history-items">
                {conversations.map((item) => (
                  <li key={item.id}>
                    <button
                      type="button"
                      className={[
                        "history-item",
                        item.id === activeId ? "history-item--active" : "",
                      ]
                        .filter(Boolean)
                        .join(" ")}
                      onClick={() => {
                        onSelect(item.id);
                        onCloseMobile();
                      }}
                      title={item.title}
                    >
                      <span className="history-title">{item.title}</span>
                    </button>
                    <button
                      type="button"
                      className="history-delete"
                      title="Delete conversation"
                      onClick={() => onDelete(item.id)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <div className="sidebar-history sidebar-history--collapsed" />
        )}

        <div className="sidebar-bottom">
          {!collapsed ? (
            <p className="sidebar-footnote">
              Session history stays in this browser only.
            </p>
          ) : null}
        </div>
      </aside>
    </>
  );
}
