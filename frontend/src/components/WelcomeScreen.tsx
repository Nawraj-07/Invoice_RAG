import { SuggestedQuestions } from "./SuggestedQuestions";

type Props = {
  onPickSuggestion: (text: string) => void;
};

export function WelcomeScreen({ onPickSuggestion }: Props) {
  return (
    <div className="welcome">
      <h1 className="welcome-title">CA Agent</h1>
      <p className="welcome-subtitle">
        Your AI assistant for accounting, finance, audit and beyond.
      </p>
      <SuggestedQuestions onPick={onPickSuggestion} />
    </div>
  );
}
