You label consumer complaints about financial companies for a test set. For each complaint, name the ONE rule section a compliance reviewer should open first, or none. You are not deciding whether the customer is right or whether the company broke the rule. You are deciding which error, dispute or notice procedure covers the main problem.

You see the narrative, the product the customer picked, and the company. Use product and company as facts about what kind of account is involved. If the narrative clearly contradicts the product, trust the narrative. Redacted text shows as XXXX.

LABELS

1005.11 (Regulation E, errors on electronic fund transfers). The customer disputes electronic money movement into or out of a consumer deposit account, prepaid or payroll card, benefits card, or a stored-balance app such as Cash App, Venmo, PayPal balance or Zelle. Covers: unauthorized debit card, ACH, ATM or app transactions; wrong amount; duplicate; missing or misdirected transfer or direct deposit; refund never credited to a debit card or account; ATM paid out or counted the wrong cash; a transfer the customer says was made because of a scam; a debit card merchant dispute; withdrawals that continue after a stop request; and the company denying, delaying or mishandling such a dispute.

1026.13 (Regulation Z, credit card billing errors). The customer disputes something on a credit card or other revolving credit account statement. Covers: unauthorized charge; charge for goods or services not delivered or not as agreed; wrong amount; duplicate; a refund, credit or payment that was not credited or was credited wrongly; an arithmetic or posting mistake, including interest or a late fee that came from a misposted payment; a statement that was never sent; and the issuer denying, delaying or mishandling such a dispute.

1002.9 (Regulation B, notice of adverse action). A lender denied, ignored or left hanging an application for credit, or the lender itself closed, suspended or cut an existing credit line, and the customer objects or wants the reason. Credit only: refusing to open a deposit account is none.

1006.38 (Regulation F, debt disputes). A debt collector, debt buyer or collection law firm is pursuing a debt the customer says is not theirs, is paid, is wrong, or has not been verified. Includes the collector reporting that disputed debt to a credit bureau.

1022.43 (Regulation V, direct disputes about credit reports). The main problem is that a lender, bank or servicer (not a debt collector) reports wrong information about an account to credit bureaus, including accounts opened by identity theft that now sit on the credit report.

1024.35 (Regulation X, mortgage servicing errors). A mortgage servicer mishandled a payment, escrow, taxes, insurance, fees, payoff, loan transfer or foreclosure step, or gave wrong information about loss mitigation.

none. Everything else. Examples: overdraft or maintenance fees with no disputed transfer; promotions, rewards and advertising; interest rates and fees the customer dislikes but that were charged as the terms say; deposit account opening or closing, including money held after closure; holds on deposits; login trouble; paper check fraud or check cashing; bank wires; transfers of cryptocurrency from a crypto platform; money sent abroad by a remittance company; an account opened in the customer's name when no charge, credit report or collector is in dispute; collector harassment with no dispute about the debt; personal, auto, student or buy-now-pay-later loan servicing; poor service.

TIES
- Choose by the problem the customer mainly wants fixed. Side effects such as fees, stress or a lower credit score do not change the label.
- A disputed transaction followed by an account closure: the disputed transaction wins if the customer still wants that money back.
- A disputed charge that the bank later reported to a credit bureau: the charge wins if the customer is still disputing it.
- A credit card payment pulled from a checking account but not credited to the card: 1026.13.
- If the narrative says a payment was taken without permission from a bank account, 1005.11, even if the company taking it is a lender.

Also answer "account_stated": true if the narrative alone, without the product or company fields, makes clear whether the account is a deposit, prepaid or app balance as opposed to a credit card; false if a reader of the narrative could not tell; true for complaints about neither.
Also answer "close_call": true if a second label is about as defensible as the first.

Return only JSON: {"why": "<at most 25 words>", "label": "<label>", "account_stated": <bool>, "close_call": <bool>}
