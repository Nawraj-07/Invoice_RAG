import type { ReactNode } from "react";

type Props = {
  children: ReactNode;
};

/** Full-width chat stage — history/KB live in the app sidebar under PDF-Xcel. */
export function ChatWorkspace({ children }: Props) {
  return (
    <div className="chat-workspace">
      <header className="chat-workspace-pagehead">
        <h1>Chatbot</h1>
        <p>AI assistant for CA practice — grounded in your uploaded PDFs.</p>
      </header>

      <div className="chat-workspace-body chat-workspace-body--single">
        <section className="chat-pane">{children}</section>
      </div>
    </div>
  );
}
