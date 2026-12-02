const SUGGESTIONS = [
  "What are the GST return filing deadlines for the current financial year?",
  "Explain when TDS must be deducted on professional fees under Section 194J.",
  "Draft a short professional email to a client requesting bank statements for year-end audit.",
  "What documents are typically required for ITR filing for a salaried individual?",
];

type Props = {
  onPick: (text: string) => void;
};

export function SuggestedQuestions({ onPick }: Props) {
  return (
    <div className="suggestions suggestions--portal">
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
