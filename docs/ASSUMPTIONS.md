# InvoiceIQ – Design Assumptions

## A1 PO Amounts Are Gross (Tax-Inclusive) Authorised Amounts
Purchase order amounts represent the total authorised spend inclusive of any applicable taxes. When comparing an invoice total against the PO amount, no tax adjustment is performed on the PO side.

## A2 Only APPROVED Invoices Consume PO Balance
The running PO balance (sum of invoice totals) is calculated from invoices whose `final_status` is `APPROVED`. Invoices in any other state (`PENDING_REVIEW`, `ON_HOLD`, `REJECTED`) do not reduce the available balance.

## A3 Single Currency (USD)
All vendors, purchase orders, and invoices in the seed dataset use USD. Cross-currency comparison is not implemented in this phase.

## A4 Vendor and PO Data Are Synthetic
All vendor names, purchase order numbers, amounts, and line items are synthetic and created solely for development and testing purposes. Any resemblance to real organisations is coincidental.
