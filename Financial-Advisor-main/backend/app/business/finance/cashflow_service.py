"""
Cash Flow Service — Phase 6.

Computes cash flow from actual accounting data (journal entries + account balances).

Three sections:
  Operating  → Revenue collections, expense payments, tax payments, payroll
  Investing  → Fixed asset purchases/sales (account type = FIXED_ASSET)
  Financing  → Loan proceeds/repayments, owner injections/withdrawals

Also calculates:
  Burn Rate  → Average monthly cash outflow (last 3 months)
  Runway     → Cash balance / monthly burn
  Free Cash Flow → Operating CF - CapEx
"""
from datetime import datetime, timedelta
from typing import Optional


async def get_cash_flow(
    org_id: str, db,
    start_date: datetime,
    end_date: datetime,
) -> dict:
    """
    Build direct Cash Flow Statement from actual CASH/BANK movements in POSTED
    journal entries for the period.
    Unpaid accrual entries (e.g. DR Accounts Receivable / CR Revenue) do NOT touch
    CASH/BANK accounts and therefore are NOT counted as cash inflow until paid.
    """
    # Fetch all active accounts for this org to classify cash vs counterpart lines
    account_map: dict[str, dict] = {}
    async for acc in db.accounts.find({"org_id": org_id}):
        account_map[acc["code"]] = acc

    cash_codes = {
        code for code, acc in account_map.items()
        if acc.get("account_sub_type") in ("CASH", "BANK")
    }

    # Fetch POSTED entries in the date window (exclude voided entries)
    entries = [
        doc async for doc in db.journal_entries.find({
            "org_id": org_id,
            "status": "POSTED",
            "date": {"$gte": start_date, "$lte": end_date},
        })
    ]

    operating_in = 0.0
    operating_out = 0.0
    investing_out = 0.0
    investing_in = 0.0
    financing_in = 0.0
    financing_out = 0.0
    op_lines = []
    inv_lines = []
    fin_lines = []

    for entry in entries:
        lines = entry.get("lines", [])
        cash_net = 0.0
        non_cash_lines = []
        for line in lines:
            code = line.get("account_code", "")
            debit = float(line.get("debit", 0.0) or 0.0)
            credit = float(line.get("credit", 0.0) or 0.0)
            if code in cash_codes:
                # For ASSET (CASH/BANK), debit increases cash, credit decreases cash
                cash_net += (debit - credit)
            else:
                non_cash_lines.append(line)

        cash_net = round(cash_net, 2)
        # Skip non-cash accrual entries (e.g., unpaid AR invoices) & internal cash-to-cash transfers
        if abs(cash_net) < 0.005 or not non_cash_lines:
            continue

        # Classify cash movement using the counterpart non-cash lines in the entry
        total_counter_weight = sum(abs(float(l.get("debit", 0) or 0) - float(l.get("credit", 0) or 0)) for l in non_cash_lines)
        if total_counter_weight <= 0:
            continue

        for line in non_cash_lines:
            code = line.get("account_code", "")
            acc = account_map.get(code, {})
            acc_type = line.get("account_type") or acc.get("account_type", "")
            acc_sub = acc.get("account_sub_type", "")
            name = line.get("account_name") or acc.get("name") or code
            line_weight = abs(float(line.get("debit", 0) or 0) - float(line.get("credit", 0) or 0))
            allocated = round(abs(cash_net) * (line_weight / total_counter_weight), 2)
            if allocated <= 0:
                continue

            is_inflow = cash_net > 0

            if acc_sub == "FIXED_ASSET":
                if is_inflow:
                    investing_in += allocated
                    inv_lines.append({"label": f"Sale: {name}", "amount": allocated, "type": "inflow"})
                else:
                    investing_out += allocated
                    inv_lines.append({"label": f"Purchase: {name}", "amount": allocated, "type": "outflow"})
            elif acc_sub in ("LOANS", "LONG_TERM_LIABILITY"):
                if is_inflow:
                    financing_in += allocated
                    fin_lines.append({"label": f"Loan proceeds: {name}", "amount": allocated, "type": "inflow"})
                else:
                    financing_out += allocated
                    fin_lines.append({"label": f"Loan repayment: {name}", "amount": allocated, "type": "outflow"})
            elif acc_sub == "OWNERS_EQUITY" or acc_type == "EQUITY":
                if is_inflow:
                    financing_in += allocated
                    fin_lines.append({"label": f"Capital injection: {name}", "amount": allocated, "type": "inflow"})
                else:
                    financing_out += allocated
                    fin_lines.append({"label": f"Owner withdrawal: {name}", "amount": allocated, "type": "outflow"})
            else:
                # Operating cash flow: collections from AR/Revenue, payments to AP/Expenses/Payroll/Tax
                if is_inflow:
                    operating_in += allocated
                    op_lines.append({"label": name, "amount": allocated, "type": "inflow"})
                else:
                    operating_out += allocated
                    op_lines.append({"label": name, "amount": allocated, "type": "outflow"})

    operating_cf = round(operating_in - operating_out, 2)
    investing_cf = round(investing_in - investing_out, 2)
    financing_cf = round(financing_in - financing_out, 2)
    net_cf = round(operating_cf + investing_cf + financing_cf, 2)
    free_cf = round(operating_cf - investing_out, 2)

    # ── Opening & closing cash balance ────────────────────────────────────────
    cash_accounts = [
        a for a in account_map.values()
        if a.get("account_sub_type") in ("CASH", "BANK") and a.get("is_active", True)
    ]

    closing_cash = round(sum(a.get("current_balance", 0) for a in cash_accounts), 2)
    opening_cash = round(closing_cash - net_cf, 2)

    return {
        "period_start":   start_date.isoformat(),
        "period_end":     end_date.isoformat(),
        "opening_cash":   opening_cash,
        "closing_cash":   closing_cash,
        "operating": {
            "inflow":     round(operating_in, 2),
            "outflow":    round(operating_out, 2),
            "net":        operating_cf,
            "lines":      op_lines[:20],
        },
        "investing": {
            "inflow":     round(investing_in, 2),
            "outflow":    round(investing_out, 2),
            "net":        investing_cf,
            "lines":      inv_lines,
        },
        "financing": {
            "inflow":     round(financing_in, 2),
            "outflow":    round(financing_out, 2),
            "net":        financing_cf,
            "lines":      fin_lines,
        },
        "net_cash_flow":  net_cf,
        "free_cash_flow": free_cf,
    }


async def get_cash_metrics(org_id: str, db) -> dict:
    """
    Compute burn rate, runway, and monthly cash trend.
    Burn rate = avg monthly net cash outflow over last 3 months.
    Runway = current cash / monthly burn (in months).
    """
    now = datetime.utcnow()

    # Current cash balance
    cash_accounts = await db.accounts.find(
        {"org_id": org_id, "account_sub_type": {"$in": ["CASH", "BANK"]}, "is_active": True}
    ).to_list(length=None)
    cash_balance = round(sum(a.get("current_balance", 0) for a in cash_accounts), 2)

    # Monthly cash flow for last 6 months
    monthly = []
    for i in range(5, -1, -1):
        target      = now.replace(day=1) - timedelta(days=i * 30)
        m_start     = target.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        m_end_month = m_start.month + 1 if m_start.month < 12 else 1
        m_end_year  = m_start.year if m_start.month < 12 else m_start.year + 1
        m_end       = datetime(m_end_year, m_end_month, 1) - timedelta(seconds=1)

        cf = await get_cash_flow(org_id, db, m_start, m_end)
        monthly.append({
            "month":       m_start.strftime("%Y-%m"),
            "net_cf":      cf["net_cash_flow"],
            "operating":   cf["operating"]["net"],
            "cash_in":     cf["operating"]["inflow"],
            "cash_out":    cf["operating"]["outflow"],
        })

    # Burn rate = avg outflow last 3 months (where outflow > inflow)
    last_3 = monthly[-3:]
    burn_months = [abs(m["operating"]) for m in last_3 if m["operating"] < 0]
    burn_rate   = round(sum(burn_months) / len(burn_months), 2) if burn_months else 0.0

    runway_months = round(cash_balance / burn_rate, 1) if burn_rate > 0 else None

    return {
        "cash_balance":   cash_balance,
        "burn_rate":      burn_rate,
        "runway_months":  runway_months,
        "runway_label":   (
            f"~{runway_months:.1f} months" if runway_months
            else "Sufficient (positive cash flow)"
        ),
        "monthly_trend":  monthly,
    }
