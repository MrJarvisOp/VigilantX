# Account Drain & High-Value Transfer Policy

- **Full Balance Drain (`newbalanceOrig == 0`):** If a transaction transfers or cashes out nearly the entire available balance (`balance_diff_orig` close to `oldbalanceOrg` and `newbalanceOrig == 0`), treat it as high-risk account takeover or mule drain indicator.
- **High-Value Threshold:** Transactions above `200,000` in `TRANSFER` or `CASH_OUT` require enhanced investigation, especially when destination balance changes do not match expected settlement patterns.
- **Zero Destination Credit Anomaly (`balance_diff_dest == 0`):** A `TRANSFER` where `amount > 0` but `newbalanceDest` remains unchanged (`balance_diff_dest == 0`) warrants manual review for routing or ledger anomalies.