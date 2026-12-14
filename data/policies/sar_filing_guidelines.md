# Suspicious Activity Report (SAR) Drafting Guidelines

- **Required Elements:** Every escalated alert must summarize the transaction amount, channel/type, origin/destination balance changes, top ML risk drivers, and matching internal policy rules.
- **Evidence-Backed Reasoning:** Never invent external customer facts not present in the transaction record or database history; clearly state what is observed vs. what requires analyst verification.
- **Recommended Action:** Conclude with a clear analyst disposition such as `HOLD_AND_VERIFY`, `FREEZE_PENDING_REVIEW`, or `CLEAR_FALSE_POSITIVE`.