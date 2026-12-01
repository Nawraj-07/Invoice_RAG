# Conversion fixtures (local only)

Place redacted bank-statement samples here for regression testing.

Suggested layout:

```
hdfc/
  statement.pdf          # redacted HDFC statement (do not commit real PII)
  expected_summary.json  # optional expected OB/DR/CR/CB counts
```

`expected_summary.json` example:

```json
{
  "opening_balance": "452663.77",
  "debit_count": 49,
  "credit_count": 30,
  "total_debits": "9540779.08",
  "total_credits": "10010961.00",
  "closing_balance": "922845.69",
  "transaction_count": 79
}
```

Do **not** commit real customer statements into Git. Keep samples redacted or gitignored.
