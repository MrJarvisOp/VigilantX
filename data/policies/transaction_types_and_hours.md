# Transaction Channel & Off-Hours Risk Rules

- **High-Risk Channels:** Fraudulent activity in payment logs is concentrated in `TRANSFER` and `CASH_OUT` operations; `PAYMENT`, `DEBIT`, and `CASH_IN` carry lower baseline fraud exposure.
- **Off-Peak / Unusual Hours:** Transactions occurring during late-night or early-morning hours (`hour_of_day` between `0` and `5`) combined with large balance drains increase suspicion scores.
- **Escalation Rule:** Any transaction with `risk_score >= 0.5` and at least two risk drivers (`balance_diff_orig`, `newbalanceOrig`, `amount`, or `type_encoded`) must be escalated to Tier 2 investigation.