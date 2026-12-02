import { SuggestedQuestions } from "./SuggestedQuestions";

type Props = {
  onPickSuggestion: (text: string) => void;
};

export function WelcomeScreen({ onPickSuggestion }: Props) {
  return (
    <div className="welcome welcome--portal">
      <div className="chat-pane-banner">
        <div>
          <h2 className="chat-pane-title">CA practice intelligence</h2>
          <p className="chat-pane-sub">Ask about tax, audit, GST, or draft client emails.</p>
        </div>
      </div>
      <div className="welcome-empty">
        <p className="welcome-empty-copy">
          Start a conversation, or pick a suggested question below.
        </p>
        <SuggestedQuestions onPick={onPickSuggestion} />
      </div>
    </div>
  );
}
