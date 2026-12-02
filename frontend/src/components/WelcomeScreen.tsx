import { SuggestedQuestions } from "./SuggestedQuestions";

type Props = {
  onPickSuggestion: (text: string) => void;
};

export function WelcomeScreen({ onPickSuggestion }: Props) {
  return (
    <div className="welcome welcome--portal">
      <div className="welcome-empty">
        <p className="welcome-empty-copy">
          Start a conversation, or pick a suggested question below.
        </p>
        <SuggestedQuestions onPick={onPickSuggestion} />
      </div>
    </div>
  );
}
