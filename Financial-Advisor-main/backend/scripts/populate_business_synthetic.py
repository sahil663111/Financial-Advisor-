"""
Realistic Real-World Synthetic Business Data Populator for AI Financial OS.

Populates Indian B2B SaaS / Services financial records in MongoDB across every
business module without breaking existing user data or Trial Balance parity:
  1. Complete standard Chart of Accounts (non-destructive merge by account code)
  2. Balanced double-entry Journal Entries (posted via journal_service.create_journal_entry)
     spanning 12 consecutive months of revenue accruals, customer collections, vendor bills,
     payroll, CapEx, term loan financing, and GST remittances
  3. B2B Invoices with customer payment-delay personalities + realistic GST (CGST/SGST & IGST)
     so ML invoice-delay training & open-invoice risk scoring run on org data
  4. Approved/pending Business Expenses, Vendor Bills, and Expense Anomalies (Isolation Forest)
  5. TDS deductions & challans (Sec 194C, 194J, 194I, 194H, 192 for Form 26Q/24Q)
  6. Bank Reconciliation ML feedback rows (accepted + rejected pairs for LogisticRegression ranker)
  7. Recent Monthly Payroll Runs synced to employees
  8. Refreshed ML Forecasts, Credit Risk, Financial Health, Proactive Notifications & Financial Twin link

Run:
    python scripts/populate_business_synthetic.py
"""
import asyncio
from datetime import datetime, timedelta
import os
import random
import sys
import uuid

from bson import ObjectId
from dateutil.relativedelta import relativedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.business.accounting.coa_service import _DEFAULT_ACCOUNTS
from app.business.accounting.journal_schemas import CreateJournalEntryRequest, JournalLineRequest
from app.business.accounting.journal_service import create_journal_entry
from app.business.accounting.trial_balance_service import get_trial_balance
from app.business.finance.cashflow_service import get_cash_metrics
from app.business.ml.anomaly_service import detect_expense_anomalies
from app.business.ml.credit_risk_service import calculate_credit_risk
from app.business.ml.forecasting_service import generate_cashflow_forecast
from app.business.ml.health_score_service import calculate_health_score
from app.business.ml.invoice_delay_service import train_org_invoice_delay_model
from app.business.ml.reconciliation_service import suggest_reconciliation_matches
from app.business.ml.schemas import ReconciliationTransactionInput
from app.business.payroll.employee_service import compute_salary_summary
from app.database import connect_to_mongodb, get_db


SEED_TAG = "synthetic_business_v2"


async def _ensure_full_coa(org_id: str, db) -> int:
    """Add any missing standard Chart of Accounts codes without overwriting existing balances."""
    existing_codes = {
        doc["code"]
        async for doc in db.accounts.find({"org_id": org_id}, {"code": 1})
    }
    now = datetime.utcnow()
    to_insert = []
    for code, name, acc_type, sub_type, parent_code, is_sys in _DEFAULT_ACCOUNTS:
        if code in existing_codes:
            continue
        to_insert.append({
            "org_id": org_id,
            "code": code,
            "name": name,
            "account_type": acc_type,
            "account_sub_type": sub_type,
            "parent_code": parent_code,
            "description": None,
            "is_system": is_sys,
            "is_active": True,
            "current_balance": 0.0,
            "created_at": now,
            "updated_at": now,
        })
    if to_insert:
        await db.accounts.insert_many(to_insert)
    return len(to_insert)


def _pick_account_codes(account_codes: set[str]) -> dict[str, str]:
    """Resolve account codes cleanly across both 62-account COA and legacy 10-account COA."""
    bank = "1102" if "1102" in account_codes else "1000"
    ar = "1200"
    itc = "1600" if "1600" in account_codes else bank
    capex = "1701" if "1701" in account_codes else bank
    ap = "2101" if "2101" in account_codes else "2000"
    sal_pay = "2102" if "2102" in account_codes else ap
    tds_pay = "2103" if "2103" in account_codes else ap
    gst_pay = "2104" if "2104" in account_codes else ap
    pf_pay = "2105" if "2105" in account_codes else ap
    loan = "2201" if "2201" in account_codes else ap
    equity = "3001" if "3001" in account_codes else "3000"
    rev_saas = "4003" if "4003" in account_codes else "4000"
    rev_serv = "4002" if "4002" in account_codes else "4100"
    exp_rent = "5201" if "5201" in account_codes else "5200"
    exp_cloud = "5204" if "5204" in account_codes else "5200"
    exp_mkt = "5205" if "5205" in account_codes else "5100"
    exp_travel = "5206" if "5206" in account_codes else "5300"
    exp_prof = "5207" if "5207" in account_codes else exp_cloud
    exp_sal = "5301" if "5301" in account_codes else "5000"
    exp_pf = "5302" if "5302" in account_codes else "5000"
    exp_int = "5502" if "5502" in account_codes else exp_cloud
    return {
        "bank": bank, "ar": ar, "itc": itc, "capex": capex,
        "ap": ap, "sal_pay": sal_pay, "tds_pay": tds_pay, "gst_pay": gst_pay, "pf_pay": pf_pay,
        "loan": loan, "equity": equity, "rev_saas": rev_saas, "rev_serv": rev_serv,
        "exp_rent": exp_rent, "exp_cloud": exp_cloud, "exp_mkt": exp_mkt,
        "exp_travel": exp_travel, "exp_prof": exp_prof, "exp_sal": exp_sal,
        "exp_pf": exp_pf, "exp_int": exp_int,
    }


async def _post_balanced_monthly_journals(org_id: str, owner_user_id: str, db) -> int:
    """Post balanced realistic Indian SME journal entries (skipping if already tagged for org)."""
    already = await db.journal_entries.count_documents({"org_id": org_id, "tags": SEED_TAG})
    if already >= 10:
        return 0

    now = datetime.utcnow()
    existing_je_count = await db.journal_entries.count_documents({"org_id": org_id})
    codes = {doc["code"] async for doc in db.accounts.find({"org_id": org_id, "is_active": True}, {"code": 1})}
    c = _pick_account_codes(codes)

    # If org had 0 entries (demo@financialos.in), seed 12 full months; otherwise seed recent 3 months
    months_to_seed = 12 if existing_je_count == 0 else 3
    posted = 0
    rng = random.Random(42 if existing_je_count == 0 else 84)

    # Seed working capital facility / term loan if empty JE history so Bank 1102 stays realistic
    if existing_je_count == 0:
        start_dt = (now - relativedelta(months=11)).replace(day=2, hour=10, minute=0, second=0, microsecond=0)
        await create_journal_entry(
            org_id=org_id,
            user_id=owner_user_id,
            data=CreateJournalEntryRequest(
                date=start_dt,
                description="HDFC SME Term Loan & Working Capital Facility Drawdown",
                reference="LOAN-HDFC-001",
                tags=[SEED_TAG, "financing"],
                lines=[
                    JournalLineRequest(account_code=c["bank"], description="Bank credit", debit=1200000.0),
                    JournalLineRequest(account_code=c["loan"], description="Term loan principal", credit=1200000.0),
                ],
            ),
            db=db,
        )
        posted += 1

    # Seasonality curve matching Indian B2B SaaS + enterprise fiscal quarters (Dec/Mar peak)
    seasonal_mult = [0.84, 0.88, 1.05, 0.90, 0.94, 0.98, 1.02, 1.04, 1.10, 1.08, 1.15, 1.22]

    for m_offset in range(months_to_seed - 1, -1, -1):
        m_start = (now - relativedelta(months=m_offset)).replace(day=1, hour=10, minute=0, second=0, microsecond=0)
        # Keep every transaction timestamp <= now
        def clamp_day(d_num: int) -> datetime:
            candidate = m_start + timedelta(days=d_num - 1)
            return min(candidate, now - timedelta(hours=2))

        mult = seasonal_mult[(11 - m_offset) % 12]
        saas_rev = round((1250000.0 * mult) + rng.uniform(-35000, 55000), 2)
        serv_rev = round((410000.0 * mult) + rng.uniform(-20000, 35000), 2)
        subtotal_rev = round(saas_rev + serv_rev, 2)
        out_gst = round(subtotal_rev * 0.18, 2)
        gross_billed = round(subtotal_rev + out_gst, 2)

        # 1. Monthly SaaS + Enterprise Billing (Accrual: DR AR / CR Revenue + GST)
        await create_journal_entry(
            org_id=org_id,
            user_id=owner_user_id,
            data=CreateJournalEntryRequest(
                date=clamp_day(5),
                description=f"Monthly B2B SaaS & Enterprise Services Billing ({m_start.strftime('%b %Y')})",
                reference=f"BILL-REV-{m_start.strftime('%Y%m')}",
                tags=[SEED_TAG, "revenue"],
                lines=[
                    JournalLineRequest(account_code=c["ar"], description="Trade receivables", debit=gross_billed),
                    JournalLineRequest(account_code=c["rev_saas"], description="Subscription ARR billing", credit=saas_rev),
                    JournalLineRequest(account_code=c["rev_serv"], description="Implementation & advisory", credit=serv_rev),
                    JournalLineRequest(account_code=c["gst_pay"], description="Output GST @ 18%", credit=out_gst),
                ],
            ),
            db=db,
        )
        posted += 1

        # 2. Customer Cash Collections (DR Bank / CR AR — ~92% collected, ~88% on current month)
        collect_ratio = 0.87 if m_offset == 0 else rng.uniform(0.93, 0.99)
        collected = round(gross_billed * collect_ratio, 2)
        await create_journal_entry(
            org_id=org_id,
            user_id=owner_user_id,
            data=CreateJournalEntryRequest(
                date=clamp_day(18),
                description=f"NEFT/RTGS & Razorpay Customer Collections ({m_start.strftime('%b %Y')})",
                reference=f"RCPT-{m_start.strftime('%Y%m')}",
                tags=[SEED_TAG, "collection"],
                lines=[
                    JournalLineRequest(account_code=c["bank"], description="Bank inflow from customers", debit=collected),
                    JournalLineRequest(account_code=c["ar"], description="Settle open customer AR", credit=collected),
                ],
            ),
            db=db,
        )
        posted += 1

        # 3. Operating Costs + Input GST (AWS, WeWork, Marketing, Travel, Legal)
        cloud_cost = round(92000.0 * (0.95 + 0.03 * (12 - m_offset)), 2)
        rent_cost = 120000.0
        mkt_cost = round(65000.0 + (45000.0 if m_offset in (0, 3) else 15000.0), 2)
        travel_cost = round(28000.0 + rng.uniform(0, 14000), 2)
        prof_cost = 35000.0
        base_ops = round(cloud_cost + rent_cost + mkt_cost + travel_cost + prof_cost, 2)
        itc_gst = round(base_ops * 0.18, 2)
        total_ops_paid = round(base_ops + itc_gst, 2)

        await create_journal_entry(
            org_id=org_id,
            user_id=owner_user_id,
            data=CreateJournalEntryRequest(
                date=clamp_day(12),
                description=f"Cloud Hosting, Bengaluru Office Rent, Marketing & Professional Fees ({m_start.strftime('%b %Y')})",
                reference=f"OPEX-{m_start.strftime('%Y%m')}",
                tags=[SEED_TAG, "opex"],
                lines=[
                    JournalLineRequest(account_code=c["exp_cloud"], description="AWS & SaaS tools", debit=cloud_cost),
                    JournalLineRequest(account_code=c["exp_rent"], description="WeWork office lease", debit=rent_cost),
                    JournalLineRequest(account_code=c["exp_mkt"], description="Demand generation & events", debit=mkt_cost),
                    JournalLineRequest(account_code=c["exp_travel"], description="Client travel & mobility", debit=travel_cost),
                    JournalLineRequest(account_code=c["exp_prof"], description="CA / Legal advisory", debit=prof_cost),
                    JournalLineRequest(account_code=c["itc"], description="Input GST Credit @ 18%", debit=itc_gst),
                    JournalLineRequest(account_code=c["bank"], description="Vendor bank disbursements", credit=total_ops_paid),
                ],
            ),
            db=db,
        )
        posted += 1

        # 4. Monthly Payroll Accrual + Bank Disbursement
        gross_sal = 780000.0
        pf_emp_r = 21600.0
        tds_sal = 68500.0
        pf_tot = 43200.0
        net_sal = round(gross_sal - 21600.0 - tds_sal, 2)
        await create_journal_entry(
            org_id=org_id,
            user_id=owner_user_id,
            data=CreateJournalEntryRequest(
                date=clamp_day(26 if m_offset > 0 else max(1, now.day - 1)),
                description=f"Payroll Accrual & Salary Disbursement ({m_start.strftime('%b %Y')})",
                reference=f"PAY-{m_start.strftime('%Y%m')}",
                tags=[SEED_TAG, "payroll"],
                lines=[
                    JournalLineRequest(account_code=c["exp_sal"], description="Monthly employee salaries", debit=gross_sal),
                    JournalLineRequest(account_code=c["exp_pf"], description="Employer PF contribution", debit=pf_emp_r),
                    JournalLineRequest(account_code=c["bank"], description="Net salaries paid via NEFT", credit=net_sal),
                    JournalLineRequest(account_code=c["tds_pay"], description="Sec 192 salary TDS payable", credit=tds_sal),
                    JournalLineRequest(account_code=c["pf_pay"], description="EPFO payable", credit=pf_tot),
                ],
            ),
            db=db,
        )
        posted += 1

        # 5. Term Loan EMI + CapEx in two quarters
        if existing_je_count == 0 or m_offset in (1, 0):
            await create_journal_entry(
                org_id=org_id,
                user_id=owner_user_id,
                data=CreateJournalEntryRequest(
                    date=clamp_day(10),
                    description=f"HDFC Term Loan Monthly EMI Payment ({m_start.strftime('%b %Y')})",
                    reference=f"EMI-{m_start.strftime('%Y%m')}",
                    tags=[SEED_TAG, "financing"],
                    lines=[
                        JournalLineRequest(account_code=c["loan"], description="Principal repayment", debit=45000.0),
                        JournalLineRequest(account_code=c["exp_int"], description="Interest expense", debit=9500.0),
                        JournalLineRequest(account_code=c["bank"], description="Auto-debit EMI", credit=54500.0),
                    ],
                ),
                db=db,
            )
            posted += 1

        if m_offset == 2:
            await create_journal_entry(
                org_id=org_id,
                user_id=owner_user_id,
                data=CreateJournalEntryRequest(
                    date=clamp_day(14),
                    description="Purchase of Engineering Workstations (MacBook Pro M4 Fleet)",
                    reference=f"CAPEX-{m_start.strftime('%Y%m')}",
                    tags=[SEED_TAG, "capex"],
                    lines=[
                        JournalLineRequest(account_code=c["capex"], description="Fixed asset addition", debit=240000.0),
                        JournalLineRequest(account_code=c["bank"], description="Vendor settlement", credit=240000.0),
                    ],
                ),
                db=db,
            )
            posted += 1

    return posted


async def _enrich_invoices_with_real_delays(org_id: str, owner_user_id: str, db) -> dict:
    """
    Seed 24 realistic historical PAID invoices (with customer delay profiles & CGST/IGST)
    plus current-month SENT/PARTIALLY_PAID/OVERDUE invoices for GST & Invoice Delay ML.
    """
    existing_tagged = await db.biz_invoices.count_documents({"org_id": org_id, "tags": SEED_TAG})
    if existing_tagged > 0:
        return {"inserted": 0}

    customers = [doc async for doc in db.biz_customers.find({"org_id": org_id})]
    if not customers:
        return {"inserted": 0}

    now = datetime.utcnow()
    rng = random.Random(303)
    # Assign realistic customer delay tendencies (-2 days early to +24 days late)
    delay_profiles = [
        (-2, 4),    # reliable enterprise
        (10, 22),   # slow analytics buyer
        (3, 12),    # retail chain
        (-3, 2),    # accelerator fast pay
        (2, 9),     # edtech
        (12, 28),   # healthcare slow
        (4, 14),    # retail
        (9, 25),    # logistics late
        (-1, 6),    # hosting
    ]
    skus = [
        ("Enterprise SaaS Annual Platform License", 18, "4003"),
        ("Dedicated API & Webhook Throughput Pack", 18, "4003"),
        ("FinOps Analytics & Compliance Add-on", 18, "4002"),
        ("Custom ERP Integration & Onboarding", 18, "4002"),
        ("GST & Reconciliation Advisory Setup", 12, "4002"),
    ]

    docs = []
    # 24 historical paid invoices across last 10 months
    for i in range(24):
        cust = customers[i % len(customers)]
        low_d, high_d = delay_profiles[i % len(delay_profiles)]
        days_ago_issued = 35 + i * 11
        issue_dt = now - timedelta(days=days_ago_issued)
        terms = int(cust.get("payment_terms_days") or 30)
        due_dt = issue_dt + timedelta(days=terms)
        actual_delay = rng.randint(low_d, high_d)
        paid_dt = min(due_dt + timedelta(days=actual_delay), now - timedelta(hours=6))

        sku_name, gst_pct, acc_code = skus[i % len(skus)]
        qty = float(rng.choice([1, 1, 2]))
        unit_price = round(rng.uniform(42000, 195000), 2)
        taxable = round(qty * unit_price, 2)
        gst_amt = round(taxable * gst_pct / 100.0, 2)
        is_interstate = (cust.get("state") or "Karnataka") != "Karnataka"
        if is_interstate:
            gst_type = "IGST"
            cgst, sgst, igst = 0.0, 0.0, gst_amt
        else:
            gst_type = "CGST_SGST"
            cgst = round(gst_amt / 2.0, 2)
            sgst = round(gst_amt - cgst, 2)
            igst = 0.0
        total = round(taxable + gst_amt, 2)
        inv_num = f"INV-2026-S{i+101:03d}"

        docs.append({
            "org_id": org_id,
            "invoice_number": inv_num,
            "customer_id": str(cust["_id"]),
            "customer_name": cust["name"],
            "customer_gstin": cust.get("gstin"),
            "issue_date": issue_dt,
            "due_date": due_dt,
            "items": [{
                "description": sku_name,
                "quantity": qty,
                "unit_price": unit_price,
                "discount_pct": 0.0,
                "gst_rate_pct": float(gst_pct),
                "gst_type": gst_type,
                "account_code": acc_code,
                "taxable_amount": taxable,
                "gst_amount": gst_amt,
                "cgst": cgst,
                "sgst": sgst,
                "igst": igst,
                "line_total": total,
            }],
            "subtotal": taxable,
            "total_gst": gst_amt,
            "total_amount": total,
            "amount_paid": total,
            "amount_due": 0.0,
            "status": "PAID",
            "notes": f"Standard {terms}-day Net credit terms",
            "billing_address": f"{cust.get('city', 'Bengaluru')}, {cust.get('state', 'Karnataka')}",
            "receivable_account_code": "1200",
            "revenue_account_code": acc_code,
            "gst_payable_account_code": "2104",
            "payments": [{
                "amount": total,
                "payment_date": paid_dt,
                "payment_method": rng.choice(["NEFT", "RTGS", "UPI", "RAZORPAY"]),
                "reference": f"UTR-{inv_num}",
                "bank_account_code": "1102",
                "notes": "Auto-settled bank credit",
                "recorded_by": owner_user_id,
                "recorded_at": paid_dt,
            }],
            "tags": [SEED_TAG],
            "created_by": owner_user_id,
            "created_at": issue_dt,
            "updated_at": paid_dt,
        })

    # Add 5 open current-month / recent invoices (SENT, PARTIALLY_PAID, OVERDUE) for GST + ML + Recon
    open_specs = [
        # (days_ago_issue, terms, status, paid_fraction, cust_idx, amount, gst_pct)
        (8, 30, "SENT", 0.0, 0, 185000.0, 18),
        (5, 15, "SENT", 0.0, 3, 95000.0, 18),
        (22, 30, "PARTIALLY_PAID", 0.5, 2, 160000.0, 18),
        (44, 30, "OVERDUE", 0.0, 1, 210000.0, 18),
        (39, 30, "OVERDUE", 0.0, 5, 132000.0, 12),
    ]
    for idx, (d_issue, terms, st, paid_frac, c_idx, unit_price, gst_pct) in enumerate(open_specs):
        cust = customers[c_idx % len(customers)]
        issue_dt = now - timedelta(days=d_issue)
        due_dt = issue_dt + timedelta(days=terms)
        gst_amt = round(unit_price * gst_pct / 100.0, 2)
        is_interstate = (cust.get("state") or "Karnataka") != "Karnataka"
        if is_interstate:
            gst_type, cgst, sgst, igst = "IGST", 0.0, 0.0, gst_amt
        else:
            cgst = round(gst_amt / 2.0, 2)
            sgst = round(gst_amt - cgst, 2)
            gst_type, igst = "CGST_SGST", 0.0
        total = round(unit_price + gst_amt, 2)
        paid = round(total * paid_frac, 2)
        due = round(total - paid, 2)
        inv_num = f"INV-2026-OPEN{idx+1:02d}"
        pmts = []
        if paid > 0:
            p_dt = min(issue_dt + timedelta(days=10), now - timedelta(hours=3))
            pmts.append({
                "amount": paid,
                "payment_date": p_dt,
                "payment_method": "NEFT",
                "reference": f"PART-{inv_num}",
                "bank_account_code": "1102",
                "notes": "50% milestone advance received",
                "recorded_by": owner_user_id,
                "recorded_at": p_dt,
            })

        docs.append({
            "org_id": org_id,
            "invoice_number": inv_num,
            "customer_id": str(cust["_id"]),
            "customer_name": cust["name"],
            "customer_gstin": cust.get("gstin"),
            "issue_date": issue_dt,
            "due_date": due_dt,
            "items": [{
                "description": f"Q4 Enterprise SaaS Subscription — {cust['name']}",
                "quantity": 1.0,
                "unit_price": unit_price,
                "discount_pct": 0.0,
                "gst_rate_pct": float(gst_pct),
                "gst_type": gst_type,
                "account_code": "4003",
                "taxable_amount": unit_price,
                "gst_amount": gst_amt,
                "cgst": cgst,
                "sgst": sgst,
                "igst": igst,
                "line_total": total,
            }],
            "subtotal": unit_price,
            "total_gst": gst_amt,
            "total_amount": total,
            "amount_paid": paid,
            "amount_due": due,
            "status": st,
            "notes": f"Open B2B invoice ({st})",
            "billing_address": f"{cust.get('city', 'Bengaluru')}, {cust.get('state', 'Karnataka')}",
            "receivable_account_code": "1200",
            "revenue_account_code": "4003",
            "gst_payable_account_code": "2104",
            "payments": pmts,
            "tags": [SEED_TAG],
            "created_by": owner_user_id,
            "created_at": issue_dt,
            "updated_at": issue_dt,
        })

    await db.biz_invoices.insert_many(docs)
    return {"inserted": len(docs)}


async def _ensure_current_month_bills_and_expenses(org_id: str, owner_user_id: str, db) -> dict:
    """Fix any future-dated expenses and add realistic current-month Indian B2B bills, expenses & anomalies."""
    now = datetime.utcnow()
    # Clamp any accidentally future-dated expenses/bills from earlier seeds to yesterday
    await db.biz_expenses.update_many(
        {"org_id": org_id, "date": {"$gt": now}},
        {"$set": {"date": now - timedelta(days=2), "updated_at": now}},
    )

    already_exp = await db.biz_expenses.count_documents({"org_id": org_id, "tags": SEED_TAG})
    vendors = [doc async for doc in db.biz_vendors.find({"org_id": org_id})]
    inserted_bills = 0
    inserted_exps = 0

    if already_exp == 0:
        # 5 realistic Dec 2026 operating expenses (plus 1 clear ML anomaly spike for review)
        exp_specs = [
            ("SOFTWARE", "AWS AP-South-1 Production Cluster", 88500.0, 15930.0, "NETBANKING", "APPROVED", 9),
            ("RENT", "WeWork Galaxy Bengaluru — Dec Office Lease", 120000.0, 21600.0, "NETBANKING", "APPROVED", 7),
            ("INTERNET", "JioFiber Enterprise 1Gbps Leased Line", 5499.0, 989.82, "UPI", "APPROVED", 6),
            ("TRAVEL", "Mumbai Enterprise Sales Summit Flights & Stay", 34200.0, 4104.0, "CORPORATE_CARD", "PENDING_APPROVAL", 3),
            # High outlier to trigger Isolation Forest anomaly detection
            ("MARKETING", "Year-End SaaS Summit Sponsorship & Pavilion", 340000.0, 61200.0, "NETBANKING", "APPROVED", 2),
        ]
        exp_docs = []
        for idx, (cat, desc, amt, gst, method, app_st, d_ago) in enumerate(exp_specs):
            v = vendors[idx % len(vendors)] if vendors else {}
            dt = now - timedelta(days=d_ago)
            is_igst = (v.get("state") or "Karnataka") != "Karnataka"
            cgst = 0.0 if is_igst else round(gst / 2.0, 2)
            sgst = 0.0 if is_igst else round(gst - cgst, 2)
            igst = gst if is_igst else 0.0
            exp_docs.append({
                "org_id": org_id,
                "date": dt,
                "category": cat,
                "description": desc,
                "amount": amt,
                "gst_amount": gst,
                "cgst": cgst,
                "sgst": sgst,
                "igst": igst,
                "net_amount": round(amt - gst, 2),
                "payment_method": method,
                "vendor_id": str(v["_id"]) if v else None,
                "vendor_name": v.get("name") if v else None,
                "reference": f"EXP-DEC-{idx+1:03d}",
                "expense_account_code": "5204" if cat == "SOFTWARE" else ("5201" if cat == "RENT" else "5205"),
                "bank_account_code": "1102",
                "notes": "Current month verified B2B expenditure",
                "tags": [SEED_TAG],
                "approval_status": app_st,
                "approved_by": owner_user_id if app_st == "APPROVED" else None,
                "approved_at": dt if app_st == "APPROVED" else None,
                "created_by": owner_user_id,
                "created_at": dt,
                "updated_at": dt,
            })
        await db.biz_expenses.insert_many(exp_docs)
        inserted_exps = len(exp_docs)

    already_bills = await db.biz_bills.count_documents({"org_id": org_id, "notes": {"$regex": "synthetic_business_v2"}})
    if already_bills == 0 and vendors:
        bill_specs = [
            (0, "AWS Cloud Infrastructure (Nov Cycle)", 94000.0, 18, "PAID", 18),
            (1, "Razorpay Payment Gateway Settlement Charges", 28500.0, 18, "PAID", 12),
            (3, "WeWork Bengaluru Coworking Retainer (Dec)", 120000.0, 18, "PENDING", 5),
            (5, "Dell Precision Developer Workstations (2 Units)", 196000.0, 18, "PENDING", 4),
        ]
        bill_docs = []
        for b_idx, (v_idx, desc, amt, gst_pct, st, d_ago) in enumerate(bill_specs):
            v = vendors[v_idx % len(vendors)]
            b_dt = now - timedelta(days=d_ago)
            due_dt = b_dt + timedelta(days=30)
            gst_amt = round(amt * gst_pct / 100.0, 2)
            is_igst = (v.get("state") or "Karnataka") != "Karnataka"
            cgst = 0.0 if is_igst else round(gst_amt / 2.0, 2)
            sgst = 0.0 if is_igst else round(gst_amt - cgst, 2)
            igst = gst_amt if is_igst else 0.0
            total = round(amt + gst_amt, 2)
            paid_amt = total if st == "PAID" else 0.0
            bill_docs.append({
                "org_id": org_id,
                "vendor_id": str(v["_id"]),
                "vendor_name": v["name"],
                "bill_number": f"BILL-2026-DEC-{b_idx+1:02d}",
                "bill_date": b_dt,
                "due_date": due_dt,
                "items": [{
                    "description": desc,
                    "quantity": 1.0,
                    "unit_price": amt,
                    "gst_rate_pct": float(gst_pct),
                    "gst_type": "IGST" if is_igst else "CGST_SGST",
                    "account_code": "5204",
                    "taxable_amount": amt,
                    "gst_amount": gst_amt,
                    "cgst": cgst,
                    "sgst": sgst,
                    "igst": igst,
                    "line_total": total,
                }],
                "subtotal": amt,
                "total_gst": gst_amt,
                "total_amount": total,
                "amount_paid": paid_amt,
                "amount_due": round(total - paid_amt, 2),
                "status": st,
                "notes": f"Vendor invoice ({SEED_TAG})",
                "payable_account_code": "2101",
                "expense_account_code": "5204",
                "payments": [],
                "created_by": owner_user_id,
                "created_at": b_dt,
                "updated_at": b_dt,
            })
        await db.biz_bills.insert_many(bill_docs)
        inserted_bills = len(bill_docs)

    return {"inserted_expenses": inserted_exps, "inserted_bills": inserted_bills}


async def _seed_tds_records(org_id: str, owner_user_id: str, db) -> int:
    """Seed Indian TDS deductions (Sec 194C, 194I, 194J, 194H, 192) across Form 26Q & 24Q."""
    existing = await db.biz_tds_records.count_documents({"org_id": org_id})
    if existing >= 6:
        return 0

    now = datetime.utcnow()
    records = [
        ("194I", "VENDOR", "WeWork India Management Pvt. Ltd.", "AABCW2345N", 120000.0, 10.0, 75, "DEPOSITED", "INV-WW-Q3", "Office lease TDS Q3", "0510204", "CHL260918442"),
        ("194J", "VENDOR", "V.K. Mehta & Associates (Chartered Accountants)", "AABFV8821K", 75000.0, 10.0, 62, "DEPOSITED", "CA-RET-Q3", "Statutory & GST audit fee TDS", "0510204", "CHL261007119"),
        ("194C", "VENDOR", "LogiPort Freight & Logistics Services", "AABCL1234G", 48000.0, 2.0, 48, "OVERDUE", "LP-2026-089", "Contractor logistics TDS pending challan", None, None),
        ("194I", "VENDOR", "WeWork India Management Pvt. Ltd.", "AABCW2345N", 120000.0, 10.0, 36, "DEPOSITED", "INV-WW-NOV", "Office lease TDS November", "0510204", "CHL261205882"),
        ("194J", "VENDOR", "CloudScale Security & SOC2 Auditors LLP", "AAFCC9921M", 140000.0, 10.0, 12, "DEDUCTED", "SOC2-2026-11", "Technical consulting TDS due 7th next month", None, None),
        ("194H", "VENDOR", "Apex SaaS Channel Partners Pvt. Ltd.", "AABCA4412P", 90000.0, 5.0, 8, "DEDUCTED", "COMM-DEC-04", "Enterprise reseller commission TDS", None, None),
        ("192", "EMPLOYEE", "Payroll Batch — Nov 2026 Staff Salary TDS", None, 780000.0, 8.78, 16, "DEPOSITED", "PAY-2026-11", "Section 192 salary TDS remittance", "0510204", "CHL261206310"),
        ("192", "EMPLOYEE", "Payroll Batch — Dec 2026 Accrued Salary TDS", None, 780000.0, 8.78, 2, "DEDUCTED", "PAY-2026-12", "Current month employee salary TDS", None, None),
    ]

    docs = []
    for sec, d_type, name, pan, gross, rate, days_ago, st, ref, desc, bsr, challan in records:
        p_dt = now - timedelta(days=days_ago)
        # Statutory due date: 7th of following month (April 30 if March)
        if p_dt.month == 3:
            due_dt = datetime(p_dt.year, 4, 30, 23, 59, 59)
        elif p_dt.month == 12:
            due_dt = datetime(p_dt.year + 1, 1, 7, 23, 59, 59)
        else:
            due_dt = datetime(p_dt.year, p_dt.month + 1, 7, 23, 59, 59)

        tds_amt = round(gross * rate / 100.0, 2)
        dep_dt = (due_dt - timedelta(days=2)) if st == "DEPOSITED" else None
        docs.append({
            "id": f"tds_{uuid.uuid4().hex[:12]}",
            "org_id": org_id,
            "section": sec,
            "deductee_type": d_type,
            "deductee_id": None,
            "deductee_name": name,
            "deductee_pan": pan,
            "gross_amount": gross,
            "tds_rate_pct": rate,
            "tds_amount": tds_amt,
            "payment_date": p_dt,
            "due_date": due_dt,
            "status": st,
            "invoice_or_ref": ref,
            "description": desc,
            "challan_number": challan,
            "bsr_code": bsr,
            "deposit_date": dep_dt,
            "tags": [SEED_TAG],
            "created_by": owner_user_id,
            "created_at": p_dt,
            "updated_at": now,
        })
    await db.biz_tds_records.insert_many(docs)
    return len(docs)


async def _seed_reconciliation_feedback(org_id: str, db) -> int:
    """Seed realistic bank-to-invoice/bill reconciliation training pairs (accept + reject)."""
    existing = await db.reconciliation_feedback.count_documents({"org_id": org_id})
    if existing >= 10:
        return 0

    invoices = [doc async for doc in db.biz_invoices.find({"org_id": org_id}).limit(8)]
    bills = [doc async for doc in db.biz_bills.find({"org_id": org_id}).limit(6)]
    now = datetime.utcnow()
    rows = []

    for idx, inv in enumerate(invoices[:6]):
        cname = inv.get("customer_name", "Enterprise Client")
        inum = inv.get("invoice_number", f"INV-{idx+1}")
        amt = float(inv.get("total_amount", 100000.0) or 100000.0)
        # Positive learned match
        rows.append({
            "org_id": org_id,
            "transaction_description": f"NEFT CR {cname.split()[0].upper()} {inum} SETTLEMENT",
            "transaction_amount": amt,
            "candidate_type": "INVOICE",
            "candidate_id": str(inv["_id"]),
            "candidate_label": f"{inum} {cname}",
            "candidate_amount": amt,
            "accepted": True,
            "created_at": now - timedelta(days=20 - idx * 2),
        })
        # Negative mismatched candidate to give binary ranker clear margin
        wrong_amt = round(amt * 0.42, 2)
        rows.append({
            "org_id": org_id,
            "transaction_description": f"UPI BULK TRANSFER MISC {idx+419}",
            "transaction_amount": wrong_amt,
            "candidate_type": "INVOICE",
            "candidate_id": str(inv["_id"]),
            "candidate_label": f"{inum} {cname}",
            "candidate_amount": amt,
            "accepted": False,
            "created_at": now - timedelta(days=19 - idx * 2),
        })

    for idx, bill in enumerate(bills[:4]):
        vname = bill.get("vendor_name", "Vendor")
        bnum = bill.get("bill_number", f"BILL-{idx+1}")
        amt = float(bill.get("total_amount", 50000.0) or 50000.0)
        rows.append({
            "org_id": org_id,
            "transaction_description": f"ACH DR {vname.split()[0].upper()} {bnum}",
            "transaction_amount": amt,
            "candidate_type": "BILL",
            "candidate_id": str(bill["_id"]),
            "candidate_label": f"{bnum} {vname}",
            "candidate_amount": amt,
            "accepted": True,
            "created_at": now - timedelta(days=10 - idx),
        })

    if rows:
        await db.reconciliation_feedback.insert_many(rows)
    return len(rows)


async def _ensure_recent_payroll(org_id: str, owner_user_id: str, db) -> int:
    """Ensure recent Nov/Dec 2026 payroll runs exist cleanly for the org."""
    now = datetime.utcnow()
    prev = now - relativedelta(months=1)
    exists = await db.payroll_runs.count_documents({
        "org_id": org_id,
        "period_year": prev.year,
        "period_month": prev.month,
        "status": {"$ne": "CANCELLED"},
    })
    if exists > 0:
        return 0

    employees = [doc async for doc in db.employees.find({"org_id": org_id, "status": "ACTIVE"})]
    if not employees:
        return 0

    items = []
    totals = {
        "gross": 0.0, "pf_employee": 0.0, "pf_employer": 0.0,
        "esic_employee": 0.0, "esic_employer": 0.0,
        "tds": 0.0, "professional_tax": 0.0, "other_deductions": 0.0,
        "total_deductions": 0.0, "net_salary": 0.0, "employer_cost": 0.0,
    }
    for emp in employees:
        summary = compute_salary_summary(emp)
        items.append({
            "employee_id": str(emp["_id"]),
            "employee_code": emp.get("employee_code", "EMP"),
            "full_name": emp.get("full_name", f"{emp.get('first_name','')} {emp.get('last_name','')}".strip()),
            "designation": emp.get("designation", ""),
            "department": emp.get("department", ""),
            "bank_account_number": emp.get("bank_account_number"),
            "basic_salary": emp.get("basic_salary", 0.0),
            "hra": emp.get("hra", 0.0),
            "special_allowance": emp.get("special_allowance", 0.0),
            "other_allowances": emp.get("other_allowances", 0.0),
            **summary,
        })
        for k in totals:
            if k in summary:
                totals[k] = round(totals[k] + summary[k], 2)
        totals["gross"] = round(totals["gross"] + summary.get("gross_salary", 0.0), 2)
    for k in totals:
        totals[k] = round(totals[k], 2)

    pay_dt = datetime(now.year, now.month, 1, 12, 0)
    await db.payroll_runs.insert_one({
        "org_id": org_id,
        "period_year": prev.year,
        "period_month": prev.month,
        "period_label": prev.strftime("%B %Y"),
        "payment_date": pay_dt,
        "status": "PAID",
        "employee_count": len(items),
        "items": items,
        "totals": totals,
        "notes": f"Monthly payroll disbursed via HDFC Corporate ({SEED_TAG})",
        "salary_expense_account": "5301",
        "pf_expense_account": "5302",
        "esic_expense_account": "5303",
        "bank_account_code": "1102",
        "salary_payable_account": "2102",
        "tds_payable_account": "2103",
        "pf_payable_account": "2105",
        "esic_payable_account": "2106",
        "journal_entry_id": None,
        "created_by": owner_user_id,
        "created_at": pay_dt,
        "updated_at": pay_dt,
    })
    return 1


async def _ensure_twin_link(db) -> bool:
    """Connect demo@financialos.in (Arjun Mehta) to his active Business Org for Financial Twin workflows."""
    demo_user = await db.users.find_one({"email": "demo@financialos.in"})
    if not demo_user:
        return False
    uid = str(demo_user["_id"])
    member = await db.org_members.find_one({"user_id": uid})
    if not member:
        return False
    oid = member["org_id"]
    org = await db.organizations.find_one({"_id": ObjectId(oid)}) if ObjectId.is_valid(oid) else None
    now = datetime.utcnow()
    await db.twin_links.update_one(
        {"user_id": uid, "org_id": oid},
        {
            "$set": {
                "user_id": uid,
                "org_id": oid,
                "org_name": org.get("name") if org else "TechNova Solutions Pvt. Ltd.",
                "org_role": member.get("role", "OWNER"),
                "allow_personal_to_business_reads": True,
                "allow_business_to_personal_reads": True,
                "is_active": True,
                "notes": "Demo Financial Twin bidirectional consent link",
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        },
        upsert=True,
    )
    return True


async def populate_all() -> None:
    await connect_to_mongodb()
    db = get_db()
    orgs = [doc async for doc in db.organizations.find({"is_active": {"$ne": False}})]
    print(f"Found {len(orgs)} organization(s) in {db.name}")

    for org in orgs:
        oid = str(org["_id"])
        owner_id = str(org.get("created_by") or "")
        if not owner_id:
            mem = await db.org_members.find_one({"org_id": oid, "role": "OWNER"})
            owner_id = str(mem["user_id"]) if mem else "system"

        coa_added = await _ensure_full_coa(oid, db)
        je_added = await _post_balanced_monthly_journals(oid, owner_id, db)
        inv_res = await _enrich_invoices_with_real_delays(oid, owner_id, db)
        exp_res = await _ensure_current_month_bills_and_expenses(oid, owner_id, db)
        tds_added = await _seed_tds_records(oid, owner_id, db)
        recon_added = await _seed_reconciliation_feedback(oid, db)
        pay_added = await _ensure_recent_payroll(oid, owner_id, db)

        # Trigger live ML pipelines & verify Trial Balance
        tb = await get_trial_balance(oid, db)
        cash = await get_cash_metrics(oid, db)
        anoms = await detect_expense_anomalies(oid, db, days_back=45)
        try:
            inv_ml = await train_org_invoice_delay_model(oid, db)
        except Exception as exc:
            inv_ml = {"trained": False, "error": str(exc)}
        fc = await generate_cashflow_forecast(oid, db, months_back=12, forecast_months=6)
        cr = await calculate_credit_risk(oid, db)
        hs = await calculate_health_score(oid, db)
        sample_open = await db.biz_invoices.find_one({"org_id": oid, "status": {"$in": ["SENT", "OVERDUE", "PARTIALLY_PAID"]}})
        sample_amt = float(sample_open.get("amount_due", 112100.0)) if sample_open else 112100.0
        sample_desc = f"NEFT CR {sample_open.get('customer_name', 'CLIENT').split()[0].upper()} {sample_open.get('invoice_number', '')}" if sample_open else "NEFT CR STARTUPHUB INV PAYMENT"
        recon_sample = await suggest_reconciliation_matches(
            oid,
            ReconciliationTransactionInput(
                date=datetime.utcnow(),
                amount=sample_amt,
                description=sample_desc,
                direction="CREDIT",
            ),
            db,
        )

        print(
            f"\n[ORG {oid} - {org.get('name')}]\n"
            f"  COA added={coa_added}, JE posted={je_added}, Invoices={inv_res['inserted']}, "
            f"Expenses={exp_res['inserted_expenses']}, Bills={exp_res['inserted_bills']}, "
            f"TDS={tds_added}, ReconFB={recon_added}, Payroll={pay_added}\n"
            f"  TrialBalance balanced={tb['is_balanced']} (Dr={tb['total_debits']:,.2f} Cr={tb['total_credits']:,.2f})\n"
            f"  CashBalance={cash.get('cash_balance', 0):,.2f}, Runway={cash.get('runway_months')}m\n"
            f"  Anomalies={len(anoms)}, InvoiceML={inv_ml}, "
            f"ForecastPts={len(fc.revenue_forecast)}, CreditScore={cr.score} ({cr.risk_category}), "
            f"HealthScore={hs.score} ({hs.status}), ReconSuggestions={len(recon_sample.get('suggestions', []))}"
        )

    linked = await _ensure_twin_link(db)
    print(f"\nFinancial Twin link active for demo@financialos.in: {linked}")


if __name__ == "__main__":
    asyncio.run(populate_all())
