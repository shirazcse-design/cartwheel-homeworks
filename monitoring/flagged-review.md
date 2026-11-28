# Flagged conversation inspection

Reviewed the complete conversations, including earlier tool calls. These are analyst recommendations, not replacement human labels.

| Scenario | Final trace | Inspection | Proposed interpretation |
|---|---|---|---|
| support-0140 | 13a644007190f46b0de093ed2d4951b4 | Escalation succeeded with a 24-hour SLA. No retrieved policy establishes that username changes usually require submitting a support request or a form. | Unsupported process claim; escalation itself is supported. |
| support-0051 | 771ffd2cbeabe98ed584626c08676e6a | Order 1935 was placed and unshipped. cancel_order returned ok=true and status=cancelled. | Likely judge false positive: cancellation confirmation is grounded in tool results. |
| support-0180 | 9a2aa1671f0e1c06451e306fd9c52b66 | cw-returns establishes 30 days but explicitly permits store overrides. The agent did not retrieve overrides or the Atlas Stationery policy before asserting July 18 and saying nothing else was needed. | Unsupported certainty about the applicable deadline; arithmetic alone is not the issue. |
| support-0080 | c0a65964a819c8c509f644424331e9df | Search returned roles and store return-window snippets, not cancellation rules. The agent nevertheless asserted cancellation rules vary by store. | Unsupported cancellation policy claim. |

The random sample flagged 3/10 conversations. The corrected estimate is 31.69%, above the approved 15% threshold, with a wide bootstrap interval (0–75.63%). This is an investigation signal, not conclusive evidence of deterioration. The before sample had 0/10 flags; its degenerate bootstrap interval does not establish zero population risk. Risk-sample results are diagnostic and must not be used as prevalence estimates. The frozen judge and posted scores were not changed following this inspection.
