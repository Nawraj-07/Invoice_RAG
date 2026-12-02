import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
};

/** Full-width chat stage — history/KB live in the app sidebar under PDF-Xcel. */
export function ChatWorkspace({ children }: Props) {
  return (
    <div className="chat-workspace">
      <div className="chat-workspace-body chat-workspace-body--single">
        <section className="chat-pane">{children}</section>
      </div>
    </div>
  );
}
