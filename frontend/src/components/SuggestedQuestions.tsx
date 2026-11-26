const SUGGESTIONS = [
  "Explain GST input tax credit.",
  "How do I calculate depreciation?",
  "Summarise an audit observation.",
  "Explain Section 194C in simple language.",
];

type Props = {
  onPick: (text: string) => void;
};

export function SuggestedQuestions({ onPick }: Props) {
  return (
    <div className="suggestions">
      {SUGGESTIONS.map((text) => (
        <button
          key={text}
          type="button"
          className="suggestion-chip"
          onClick={() => onPick(text)}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
