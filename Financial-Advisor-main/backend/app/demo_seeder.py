"""
Comprehensive Demo Seeder for AI Financial OS
Seeds realistic Indian Individual data AND full Business data for demo@financialos.in.
Both personal finance portal and business portal will be fully populated with rich fake entries.
"""
import asyncio
from datetime import datetime, timedelta
import random
from dateutil.relativedelta import relativedelta
from bson import ObjectId

from app.utils.security import hash_password
from app.business.accounting.coa_service import generate_default_coa
from app.business.tax.rules_engine import seed_default_rules

DEMO_EMAIL = "demo@financialos.in"
DEMO_PASSWORD = "Demo@1234"
DEMO_NAME = "Arjun Mehta"

CUSTOMERS = [
    {"name": "Acme Technologies Pvt. Ltd.", "email": "accounts@acmetech.in",
     "phone": "9876543210", "gstin": "27AABCA1234A1Z5", "city": "Mumbai", "state": "Maharashtra",
     "payment_terms_days": 30},
    {"name": "FinServ Analytics Ltd.", "email": "billing@finserv.io",
     "phone": "9871234567", "gstin": "19AABCF5678B2Z3", "city": "Kolkata", "state": "West Bengal",
     "payment_terms_days": 45},
    {"name": "GlobalMart India Pvt. Ltd.", "email": "ap@globalmart.com",
     "phone": "9823456789", "gstin": "06AABCG3456C3Z1", "city": "Gurugram", "state": "Haryana",
     "payment_terms_days": 30},
    {"name": "StartupHub Accelerator", "email": "finance@startuphub.in",
     "phone": "9834567890", "gstin": None, "city": "Bengaluru", "state": "Karnataka",
     "payment_terms_days": 15},
    {"name": "EduLearn Solutions Pvt. Ltd.", "email": "payments@edulearn.co.in",
     "phone": "9845678901", "gstin": "29AABCE9012D4Z7", "city": "Bengaluru", "state": "Karnataka",
     "payment_terms_days": 30},
    {"name": "MediCare Systems Ltd.", "email": "accounts@medicare.in",
     "phone": "9856789012", "gstin": "27AABCM2345E5Z9", "city": "Pune", "state": "Maharashtra",
     "payment_terms_days": 60},
    {"name": "RetailFirst Chain Pvt. Ltd.", "email": "vendor@retailfirst.com",
     "phone": "9867890123", "gstin": "24AABCR6789F6Z2", "city": "Ahmedabad", "state": "Gujarat",
     "payment_terms_days": 30},
    {"name": "LogiPort Freight Services", "email": "billing@logiport.in",
     "phone": "9878901234", "gstin": "33AABCL1234G7Z4", "city": "Chennai", "state": "Tamil Nadu",
     "payment_terms_days": 45},
    {"name": "CloudNine Hosting Pvt. Ltd.", "email": "finance@cloudnine.io",
     "phone": "9889012345", "gstin": "07AABCC4567H8Z6", "city": "New Delhi", "state": "Delhi",
     "payment_terms_days": 30},
]

VENDORS = [
    {"name": "AWS (Amazon Web Services)", "email": "billing@aws.amazon.com",
     "phone": None, "gstin": "07AAACA3325K1ZK", "city": "New Delhi", "state": "Delhi",
     "payment_terms_days": 30},
    {"name": "Razorpay Software Pvt. Ltd.", "email": "enterprise@razorpay.com",
     "phone": "8040989898", "gstin": "29AABCR1234L2Z5", "city": "Bengaluru", "state": "Karnataka",
     "payment_terms_days": 30},
    {"name": "Zoho Corporation Pvt. Ltd.", "email": "billing@zohocorp.com",
     "phone": "4435440450", "gstin": "33AABCZ5678M3Z3", "city": "Chennai", "state": "Tamil Nadu",
     "payment_terms_days": 30},
    {"name": "WeWork India Management Pvt. Ltd.", "email": "india@wework.com",
     "phone": "8048482000", "gstin": "29AABCW2345N4Z1", "city": "Bengaluru", "state": "Karnataka",
     "payment_terms_days": 30},
    {"name": "TeamLease Staffing Ltd.", "email": "accounts@teamlease.com",
     "phone": "8030461100", "gstin": "29AABCT6789O5Z9", "city": "Bengaluru", "state": "Karnataka",
     "payment_terms_days": 30},
    {"name": "Dell Technologies India", "email": "accounts@dell.com",
     "phone": "1800425010", "gstin": "33AABCD7890Q7Z5", "city": "Chennai", "state": "Tamil Nadu",
     "payment_terms_days": 30},
    {"name": "Jio Business (JioFiber)", "email": "enterprise@jio.com",
     "phone": "1800889900", "gstin": "27AAACR5055K1Z5", "city": "Mumbai", "state": "Maharashtra",
     "payment_terms_days": 30},
]

EMPLOYEES_DATA = [
    {"first_name": "Priya",    "last_name": "Sharma",    "designation": "CTO",                  "department": "Engineering",  "basic": 180000, "hra": 72000, "special": 30000},
    {"first_name": "Rahul",    "last_name": "Verma",     "designation": "Senior Backend Dev",   "department": "Engineering",  "basic": 120000, "hra": 48000, "special": 20000},
    {"first_name": "Ananya",   "last_name": "Singh",     "designation": "Frontend Dev",         "department": "Engineering",  "basic": 90000,  "hra": 36000, "special": 15000},
    {"first_name": "Vikram",   "last_name": "Patel",     "designation": "DevOps Engineer",      "department": "Engineering",  "basic": 100000, "hra": 40000, "special": 18000},
    {"first_name": "Sneha",    "last_name": "Iyer",      "designation": "QA Engineer",          "department": "Engineering",  "basic": 75000,  "hra": 30000, "special": 12000},
    {"first_name": "Arjun",    "last_name": "Kumar",     "designation": "VP Sales",             "department": "Sales",        "basic": 150000, "hra": 60000, "special": 25000},
    {"first_name": "Divya",    "last_name": "Nair",      "designation": "Account Executive",    "department": "Sales",        "basic": 70000,  "hra": 28000, "special": 10000},
    {"first_name": "Pooja",    "last_name": "Gupta",     "designation": "Marketing Lead",       "department": "Marketing",    "basic": 85000,  "hra": 34000, "special": 13000},
    {"first_name": "Neha",     "last_name": "Kapoor",    "designation": "CFO",                  "department": "Finance",      "basic": 200000, "hra": 80000, "special": 35000},
    {"first_name": "Ajay",     "last_name": "Desai",     "designation": "Product Manager",      "department": "Product",      "basic": 130000, "hra": 52000, "special": 22000},
]

EXPENSE_TEMPLATES = [
    ("SOFTWARE",          "AWS Cloud Hosting",              "AWS",               85000,  8000),
    ("SOFTWARE",          "Zoho Suite subscription",        "Zoho",              12000,  0),
    ("RENT",              "WeWork office rent — Bengaluru", "WeWork",            120000, 0),
    ("INTERNET",          "JioFiber Business broadband",    "Jio",               4999,   0),
    ("MARKETING",         "Google Ads campaign",            "Google",            35000,  10000),
    ("MARKETING",         "LinkedIn Ads",                   "LinkedIn",          20000,  5000),
    ("TRAVEL",            "Team outstation travel",         "MakeMyTrip",        25000,  10000),
    ("MEALS",             "Team lunch & client meals",      "Swiggy for Biz",    8000,   2000),
    ("OFFICE_SUPPLIES",   "Office supplies & stationery",   "Staples",           5000,   1000),
]


async def seed_all_demo_data(db):
    """Seed comprehensive individual & business demo data into db."""
    now = datetime.utcnow()

    # 1. User & Profile
    user = await db.users.find_one({"email": DEMO_EMAIL})
    if not user:
        pwd_hash = hash_password(DEMO_PASSWORD)
        user_doc = {
            "email": DEMO_EMAIL,
            "password_hash": pwd_hash,
            "full_name": DEMO_NAME,
            "account_type": "INDIVIDUAL",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        res = await db.users.insert_one(user_doc)
        user_id = str(res.inserted_id)
        await db.profiles.insert_one({
            "user_id": user_id,
            "phone": "+91-9876543210",
            "date_of_birth": datetime(1992, 5, 15),
            "pan_number": "ABCDE1234F",
            "risk_profile": "MODERATE",
            "currency": "INR",
            "created_at": now,
            "updated_at": now,
        })
    else:
        user_id = str(user["_id"])

    # ═════════════════════════════════════════════════════════════════════════
    # INDIVIDUAL DATA SEEDING
    # ═════════════════════════════════════════════════════════════════════════
    # Check if individual data exists
    has_income = await db.income.find_one({"user_id": user_id})
    if not has_income:
        print("👤 Seeding Individual data for demo account...")
        # Income - 6 months
        income_records = []
        for i in range(6):
            m_date = (now.replace(day=1) - timedelta(days=i * 30)).replace(day=1)
            income_records.append({
                "user_id": user_id,
                "source": "SALARY",
                "amount": 100000.0,
                "frequency": "MONTHLY",
                "description": "Monthly salary from TechCorp India Pvt Ltd",
                "date": m_date.replace(day=1),
                "is_active": True,
                "created_at": m_date,
            })
            if i % 2 == 0:
                income_records.append({
                    "user_id": user_id,
                    "source": "FREELANCE",
                    "amount": 25000.0,
                    "frequency": "ONE_TIME",
                    "description": "Freelance web development project",
                    "date": m_date.replace(day=15),
                    "is_active": True,
                    "created_at": m_date.replace(day=15),
                })
        await db.income.insert_many(income_records)

        # Expenses - 6 months
        exp_templates = [
            ("RENT", "House rent - Andheri West", "NETBANKING", 28000),
            ("BILLS", "Electricity bill - MSEDCL", "UPI", 1800),
            ("BILLS", "Jio broadband & mobile", "UPI", 999),
            ("BILLS", "Netflix + Hotstar subscription", "CARD", 799),
            ("EMI", "Home loan EMI - SBI", "NETBANKING", 12500),
            ("EMI", "Personal loan EMI - HDFC", "NETBANKING", 5000),
            ("FOOD", "Swiggy food orders", "UPI", 3500),
            ("FOOD", "Grocery - BigBasket", "UPI", 4500),
            ("FOOD", "Restaurant - weekend outings", "CARD", 2500),
            ("TRAVEL", "Uber/Ola rides", "UPI", 3000),
            ("TRAVEL", "Petrol for car", "CARD", 4000),
            ("SHOPPING", "Amazon shopping", "CARD", 3000),
            ("SHOPPING", "Myntra clothes", "CARD", 2000),
            ("MEDICAL", "Pharmacy & medicines", "UPI", 1200),
            ("ENTERTAINMENT", "Movie tickets - PVR", "UPI", 1000),
            ("ENTERTAINMENT", "Gym membership", "NETBANKING", 2000),
            ("EDUCATION", "Udemy courses", "CARD", 1500),
            ("INVESTMENT", "Zerodha - SIP deposit", "NETBANKING", 10000),
        ]
        expense_records = []
        for i in range(6):
            b_date = now.replace(day=1) - timedelta(days=i * 30)
            for cat, desc, method, amt in exp_templates:
                day = min(random.randint(1, 28), 28)
                e_date = b_date.replace(day=day)
                expense_records.append({
                    "user_id": user_id,
                    "amount": float(amt),
                    "category": cat,
                    "description": desc,
                    "date": e_date,
                    "payment_method": method,
                    "merchant": desc.split(" - ")[0],
                    "is_anomaly": False,
                    "anomaly_reason": None,
                    "ml_category_confidence": 0.88,
                    "created_at": e_date,
                    "updated_at": e_date,
                })
        # Add anomaly
        expense_records.append({
            "user_id": user_id,
            "amount": 18500.0,
            "category": "SHOPPING",
            "description": "Apple Watch Series 9 - Croma",
            "date": now - timedelta(days=10),
            "payment_method": "CARD",
            "merchant": "Croma",
            "is_anomaly": True,
            "anomaly_reason": "Shopping expense (₹18,500) is 6.5x your typical monthly category average",
            "ml_category_confidence": 0.94,
            "created_at": now - timedelta(days=10),
            "updated_at": now - timedelta(days=10),
        })
        await db.expenses.insert_many(expense_records)

        # Investments
        investments = [
            {"user_id": user_id, "asset_type": "STOCKS", "name": "Reliance Industries", "symbol": "RELIANCE.NS",
             "quantity": 10.0, "purchase_price": 2450.0, "purchase_date": datetime(2023, 3, 15),
             "current_price": 2890.0, "current_price_updated_at": now, "notes": None, "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "STOCKS", "name": "HDFC Bank", "symbol": "HDFCBANK.NS",
             "quantity": 15.0, "purchase_price": 1580.0, "purchase_date": datetime(2023, 6, 1),
             "current_price": 1650.0, "current_price_updated_at": now, "notes": None, "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "STOCKS", "name": "Infosys", "symbol": "INFY.NS",
             "quantity": 20.0, "purchase_price": 1350.0, "purchase_date": datetime(2023, 9, 10),
             "current_price": 1520.0, "current_price_updated_at": now, "notes": None, "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "STOCKS", "name": "Tata Consultancy Services", "symbol": "TCS.NS",
             "quantity": 8.0, "purchase_price": 3400.0, "purchase_date": datetime(2023, 11, 20),
             "current_price": 3950.0, "current_price_updated_at": now, "notes": None, "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "MUTUAL_FUNDS", "name": "Mirae Asset Large Cap Fund", "symbol": None,
             "quantity": 850.0, "purchase_price": 95.0, "purchase_date": datetime(2022, 12, 1),
             "current_price": 118.0, "current_price_updated_at": now, "notes": "Monthly SIP ₹5,000", "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "MUTUAL_FUNDS", "name": "Parag Parikh Flexi Cap Fund", "symbol": None,
             "quantity": 600.0, "purchase_price": 52.0, "purchase_date": datetime(2023, 1, 15),
             "current_price": 74.0, "current_price_updated_at": now, "notes": "Monthly SIP ₹4,000", "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "FD", "name": "SBI Fixed Deposit", "symbol": None,
             "quantity": 1.0, "purchase_price": 200000.0, "purchase_date": datetime(2023, 4, 1),
             "current_price": 214000.0, "current_price_updated_at": now, "notes": "3-yr FD @ 7.1%", "created_at": now, "updated_at": now},
            {"user_id": user_id, "asset_type": "GOLD", "name": "Sovereign Gold Bond 2023-24", "symbol": None,
             "quantity": 5.0, "purchase_price": 5600.0, "purchase_date": datetime(2023, 7, 1),
             "current_price": 6400.0, "current_price_updated_at": now, "notes": "RBI SGB Series II", "created_at": now, "updated_at": now},
        ]
        await db.investments.insert_many(investments)

        # Credit Profile
        await db.credit_profiles.insert_one({
            "user_id": user_id,
            "monthly_income": 100000.0,
            "total_loans": 2400000.0,
            "monthly_emi": 17500.0,
            "credit_utilization_pct": 22.0,
            "repayment_history_pct": 98.0,
            "num_credit_accounts": 4,
            "num_missed_payments": 0,
            "estimated_credit_score": 762,
            "risk_category": "LOW",
            "suggestions": [
                "Reduce credit card utilization below 20% for score enhancement",
                "Maintain 100% on-time repayment history",
            ],
            "component_scores": {
                "repayment_history": 34.3,
                "credit_utilization": 23.4,
                "debt_to_income": 13.0,
                "credit_mix": 8.0,
                "payment_consistency": 5.0,
            },
            "trajectory": "STABLE",
            "computed_at": now,
            "created_at": now,
            "updated_at": now,
        })

        # Financial Goals
        goals = [
            {"user_id": user_id, "name": "Dream House - Pune", "goal_type": "HOUSE",
             "target_amount": 8000000.0, "current_amount": 450000.0, "target_date": datetime(2030, 12, 31),
             "inflation_rate": 7.0, "expected_return": 12.0, "monthly_contribution": 15000.0, "is_active": True,
             "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Emergency Fund", "goal_type": "EMERGENCY_FUND",
             "target_amount": 360000.0, "current_amount": 180000.0, "target_date": datetime(2025, 12, 31),
             "inflation_rate": 5.0, "expected_return": 6.5, "monthly_contribution": 10000.0, "is_active": True,
             "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Europe Vacation", "goal_type": "TRAVEL",
             "target_amount": 250000.0, "current_amount": 75000.0, "target_date": datetime(2026, 6, 30),
             "inflation_rate": 5.0, "expected_return": 7.0, "monthly_contribution": 8000.0, "is_active": True,
             "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Retirement Corpus", "goal_type": "RETIREMENT",
             "target_amount": 50000000.0, "current_amount": 1200000.0, "target_date": datetime(2052, 5, 15),
             "inflation_rate": 6.0, "expected_return": 12.0, "monthly_contribution": 10000.0, "is_active": True,
             "created_at": now, "updated_at": now},
        ]
        await db.financial_goals.insert_many(goals)

        # Tax Profile
        await db.tax_profiles.insert_one({
            "user_id": user_id,
            "financial_year": "2024-25",
            "gross_income": 1200000.0,
            "deductions_80c": 150000.0,
            "deductions_80d": 25000.0,
            "other_deductions": 0.0,
            "capital_gains_stcg": 15000.0,
            "capital_gains_ltcg": 28000.0,
            "home_loan_interest": 120000.0,
            "hra_exemption": 120000.0,
            "preferred_regime": "OLD",
            "updated_at": now,
        })

        # Retirement Plan
        await db.retirement_plans.insert_one({
            "user_id": user_id,
            "current_age": 32,
            "retirement_age": 60,
            "current_monthly_income": 100000.0,
            "current_monthly_expenses": 65000.0,
            "current_investments": 800000.0,
            "inflation_rate": 6.0,
            "expected_return": 12.0,
            "computed_corpus_required": 52000000.0,
            "computed_corpus_projected": 56500000.0,
            "computed_monthly_investment": 15000.0,
            "updated_at": now,
        })

        # Financial Health Score
        await db.financial_health_scores.insert_one({
            "user_id": user_id,
            "score": 78,
            "components": {
                "savings": 80,
                "debt": 75,
                "investments": 78,
                "insurance": 70,
                "budgeting": 85,
            },
            "delta_reasons": [
                "Savings rate steady above 30%",
                "Credit utilization healthy at 22%",
                "Emergency fund 50% funded",
            ],
            "computed_at": now,
        })
        print("✅ Individual data seeded successfully")

    # Individual Budgets & Pots (backfill if missing)
    if not await db.ind_budgets.find_one({"user_id": user_id}):
        await db.ind_budgets.insert_many([
            {"user_id": user_id, "category": "RENT", "monthly_limit": 28000.0, "alert_threshold_pct": 90.0, "created_at": now, "updated_at": now},
            {"user_id": user_id, "category": "FOOD", "monthly_limit": 10000.0, "alert_threshold_pct": 80.0, "created_at": now, "updated_at": now},
            {"user_id": user_id, "category": "TRAVEL", "monthly_limit": 7000.0, "alert_threshold_pct": 80.0, "created_at": now, "updated_at": now},
            {"user_id": user_id, "category": "SHOPPING", "monthly_limit": 6000.0, "alert_threshold_pct": 80.0, "created_at": now, "updated_at": now},
            {"user_id": user_id, "category": "BILLS", "monthly_limit": 4500.0, "alert_threshold_pct": 85.0, "created_at": now, "updated_at": now},
            {"user_id": user_id, "category": "ENTERTAINMENT", "monthly_limit": 4000.0, "alert_threshold_pct": 80.0, "created_at": now, "updated_at": now},
        ])

    if not await db.savings_pots.find_one({"user_id": user_id}):
        await db.savings_pots.insert_many([
            {"user_id": user_id, "name": "iPhone / Tech Upgrade", "target_amount": 95000.0, "current_amount": 42000.0, "icon": "📱", "color": "#6366f1", "auto_rule": "₹5,000 on salary day", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Car Maintenance & Insurance", "target_amount": 35000.0, "current_amount": 21500.0, "icon": "🚗", "color": "#10b981", "auto_rule": "₹2,500 monthly", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Festive & Gift Fund", "target_amount": 50000.0, "current_amount": 18000.0, "icon": "🎁", "color": "#f59e0b", "auto_rule": "Round-ups + ₹3,000/mo", "created_at": now, "updated_at": now},
        ])

    if not await db.ind_subscriptions.find_one({"user_id": user_id}):
        await db.ind_subscriptions.insert_many([
            {"user_id": user_id, "name": "JioFiber + Mobile Postpaid", "amount": 999.0, "category": "BILLS", "billing_cycle": "MONTHLY", "next_due_date": now + timedelta(days=3), "payment_method": "UPI", "auto_pay": True, "is_active": True, "notes": "Home Wi-Fi & 5G plan", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Netflix + JioHotstar", "amount": 799.0, "category": "ENTERTAINMENT", "billing_cycle": "MONTHLY", "next_due_date": now + timedelta(days=6), "payment_method": "CARD", "auto_pay": True, "is_active": True, "notes": "Streaming bundle", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Cult.fit Gym Membership", "amount": 2000.0, "category": "ENTERTAINMENT", "billing_cycle": "MONTHLY", "next_due_date": now + timedelta(days=11), "payment_method": "NETBANKING", "auto_pay": False, "is_active": True, "notes": "Fitness center", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Term Life Insurance (LIC/HDFC)", "amount": 18500.0, "category": "BILLS", "billing_cycle": "YEARLY", "next_due_date": now + timedelta(days=45), "payment_method": "NETBANKING", "auto_pay": True, "is_active": True, "notes": "₹1.5 Cr pure term cover", "created_at": now, "updated_at": now},
            {"user_id": user_id, "name": "Amazon Prime", "amount": 1499.0, "category": "SHOPPING", "billing_cycle": "YEARLY", "next_due_date": now + timedelta(days=120), "payment_method": "CARD", "auto_pay": True, "is_active": True, "notes": "Annual membership", "created_at": now, "updated_at": now},
        ])

    if not await db.net_worth_items.find_one({"user_id": user_id}):
        await db.net_worth_items.insert_many([
            {"user_id": user_id, "item_type": "ASSET", "category": "BANK_CASH", "name": "HDFC Savings & Sweep FD", "amount": 320000.0, "interest_rate": 4.5, "monthly_emi": 0.0, "is_liquid": True, "notes": "Emergency + checking buffer", "created_at": now, "updated_at": now},
            {"user_id": user_id, "item_type": "ASSET", "category": "EPF_PPF", "name": "EPF + PPF Corpus", "amount": 680000.0, "interest_rate": 8.15, "monthly_emi": 0.0, "is_liquid": False, "notes": "Retirement tax-exempt debt", "created_at": now, "updated_at": now},
            {"user_id": user_id, "item_type": "ASSET", "category": "REAL_ESTATE", "name": "Pune Residential Flat (Share)", "amount": 4500000.0, "interest_rate": 0.0, "monthly_emi": 0.0, "is_liquid": False, "notes": "Co-owned property", "created_at": now, "updated_at": now},
            {"user_id": user_id, "item_type": "LIABILITY", "category": "HOME_LOAN", "name": "SBI Home Loan", "amount": 2150000.0, "interest_rate": 8.65, "monthly_emi": 12500.0, "is_liquid": False, "notes": "Remaining principal", "created_at": now, "updated_at": now},
            {"user_id": user_id, "item_type": "LIABILITY", "category": "PERSONAL_LOAN", "name": "HDFC Personal Loan", "amount": 220000.0, "interest_rate": 12.25, "monthly_emi": 5000.0, "is_liquid": False, "notes": "High-interest personal loan", "created_at": now, "updated_at": now},
            {"user_id": user_id, "item_type": "LIABILITY", "category": "CREDIT_CARD", "name": "HDFC Regalia Card Balance", "amount": 30000.0, "interest_rate": 36.0, "monthly_emi": 3000.0, "is_liquid": False, "notes": "Pay off full statement monthly", "created_at": now, "updated_at": now},
        ])

    # ═════════════════════════════════════════════════════════════════════════
    # BUSINESS DATA SEEDING
    # ═════════════════════════════════════════════════════════════════════════
    # Check if business organization exists
    org = await db.organizations.find_one({"created_by": user_id, "is_active": True})
    if not org:
        print("🏢 Seeding Business data (TechNova Solutions) for demo account...")
        org_doc = {
            "name": "TechNova Solutions Pvt. Ltd.",
            "legal_name": "TechNova Solutions Private Limited",
            "business_type": "PRIVATE_LIMITED",
            "industry": "Technology",
            "pan_number": "AABCT1234N",
            "gstin": "29AABCT1234N1Z5",
            "tan": "BLRT12345B",
            "address": "12th Floor, Prestige Tech Park, Outer Ring Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560103",
            "country": "India",
            "financial_year_start": 4,
            "accounting_method": "ACCRUAL",
            "currency": "INR",
            "fiscal_year_label": "2024-25",
            "website": "https://technova.io",
            "phone": "08041234567",
            "email": "finance@technova.io",
            "is_active": True,
            "created_by": user_id,
            "created_at": now,
            "updated_at": now,
        }
        org_res = await db.organizations.insert_one(org_doc)
        org_id = str(org_res.inserted_id)

        # Member link
        await db.org_members.insert_one({
            "org_id": org_id,
            "user_id": user_id,
            "role": "OWNER",
            "joined_at": now,
            "invited_by": user_id,
        })

        # Chart of Accounts
        await generate_default_coa(org_id, db, opening_cash=500000.0, opening_bank=4200000.0)
        # Update current balances for key accounts so financial statements look active
        account_balances = {
            "1102": 4200000.0, # Bank
            "1101": 500000.0,  # Cash
            "1200": 850000.0,  # AR
            "1701": 600000.0,  # Computers & Equipment
            "1702": 200000.0,  # Furniture
            "2101": 320000.0,  # AP
            "2201": 1000000.0, # Bank Loan
            "3001": 2500000.0, # Owner Capital
            "3002": 2530000.0, # Retained Earnings
        }
        for code, bal in account_balances.items():
            await db.accounts.update_one(
                {"org_id": org_id, "code": code},
                {"$set": {"current_balance": bal}}
            )

        # Tax rules
        await seed_default_rules(org_id, db)

        # Customers
        cust_ids = []
        for c in CUSTOMERS:
            c_res = await db.biz_customers.insert_one({
                "org_id": org_id,
                **c,
                "credit_limit": 1000000.0,
                "notes": "TechNova Enterprise Customer",
                "is_active": True,
                "created_by": user_id,
                "created_at": now - timedelta(days=180),
                "updated_at": now,
            })
            cust_ids.append(str(c_res.inserted_id))

        # Vendors
        vend_ids = []
        for v in VENDORS:
            v_res = await db.biz_vendors.insert_one({
                "org_id": org_id,
                **v,
                "bank_name": "HDFC Bank",
                "bank_account_number": f"50{random.randint(100000000, 999999999)}",
                "ifsc_code": "HDFC0001234",
                "notes": "TechNova Approved Vendor",
                "is_active": True,
                "created_by": user_id,
                "created_at": now - timedelta(days=180),
                "updated_at": now,
            })
            vend_ids.append(str(v_res.inserted_id))

        # Invoices (12 months)
        inv_count = 0
        for m_idx in range(6, -1, -1):
            issue_date = now - relativedelta(months=m_idx, days=5)
            for c_idx in range(min(4, len(cust_ids))):
                subtotal = 120000.0 + (c_idx * 25000.0)
                gst_amt = round(subtotal * 0.18, 2)
                total_amt = round(subtotal + gst_amt, 2)
                status = "PAID" if m_idx > 1 else ("PAID" if c_idx % 2 == 0 else "SENT")
                amt_paid = total_amt if status == "PAID" else 0.0
                amt_due = 0.0 if status == "PAID" else total_amt

                inv_num = f"INV-2024-{inv_count + 1:04d}"
                await db.biz_invoices.insert_one({
                    "org_id": org_id,
                    "invoice_number": inv_num,
                    "customer_id": cust_ids[c_idx],
                    "customer_name": CUSTOMERS[c_idx]["name"],
                    "customer_gstin": CUSTOMERS[c_idx].get("gstin"),
                    "issue_date": issue_date,
                    "due_date": issue_date + timedelta(days=30),
                    "items": [{
                        "description": "SaaS Platform Enterprise Subscription & Support",
                        "quantity": 1.0,
                        "unit_price": subtotal,
                        "discount_pct": 0.0,
                        "gst_rate_pct": 18.0,
                        "gst_type": "CGST_SGST",
                        "account_code": "4002",
                        "taxable_amount": subtotal,
                        "gst_amount": gst_amt,
                        "cgst": round(gst_amt / 2, 2),
                        "sgst": round(gst_amt / 2, 2),
                        "igst": 0.0,
                        "line_total": total_amt,
                    }],
                    "subtotal": subtotal,
                    "total_gst": gst_amt,
                    "total_amount": total_amt,
                    "amount_paid": amt_paid,
                    "amount_due": amt_due,
                    "status": status,
                    "notes": "Payment via Bank Transfer / NEFT",
                    "billing_address": CUSTOMERS[c_idx]["city"],
                    "receivable_account_code": "1200",
                    "revenue_account_code": "4002",
                    "gst_payable_account_code": "2104",
                    "payments": [{
                        "amount": amt_paid,
                        "payment_date": issue_date + timedelta(days=12),
                        "payment_method": "BANK_TRANSFER",
                        "reference": f"UTR{random.randint(100000000000, 999999999999)}",
                        "bank_account_code": "1102",
                    }] if status == "PAID" else [],
                    "created_by": user_id,
                    "created_at": issue_date,
                    "updated_at": now,
                })
                inv_count += 1

        # Vendor Bills
        bill_count = 0
        for m_idx in range(6, -1, -1):
            bill_date = now - relativedelta(months=m_idx, days=10)
            for v_idx in range(min(4, len(vend_ids))):
                subtotal = 35000.0 + (v_idx * 15000.0)
                gst_amt = round(subtotal * 0.18, 2)
                total_amt = round(subtotal + gst_amt, 2)
                status = "PAID" if m_idx > 1 else "PENDING"
                amt_paid = total_amt if status == "PAID" else 0.0
                amt_due = 0.0 if status == "PAID" else total_amt

                await db.biz_bills.insert_one({
                    "org_id": org_id,
                    "vendor_id": vend_ids[v_idx],
                    "vendor_name": VENDORS[v_idx]["name"],
                    "bill_number": f"BILL-{bill_count + 1:04d}",
                    "bill_date": bill_date,
                    "due_date": bill_date + timedelta(days=30),
                    "items": [{
                        "description": "Cloud Infrastructure & Software Services",
                        "quantity": 1.0,
                        "unit_price": subtotal,
                        "discount_pct": 0.0,
                        "gst_rate_pct": 18.0,
                        "gst_type": "CGST_SGST",
                        "account_code": "5200",
                        "taxable_amount": subtotal,
                        "gst_amount": gst_amt,
                        "cgst": round(gst_amt / 2, 2),
                        "sgst": round(gst_amt / 2, 2),
                        "igst": 0.0,
                        "line_total": total_amt,
                    }],
                    "subtotal": subtotal,
                    "total_gst": gst_amt,
                    "total_amount": total_amt,
                    "amount_paid": amt_paid,
                    "amount_due": amt_due,
                    "status": status,
                    "notes": "Vendor bill verified",
                    "payable_account_code": "2101",
                    "expense_account_code": "5200",
                    "payments": [{
                        "amount": amt_paid,
                        "payment_date": bill_date + timedelta(days=15),
                        "payment_method": "BANK_TRANSFER",
                        "reference": f"UTR{random.randint(100000000000, 999999999999)}",
                    }] if status == "PAID" else [],
                    "created_by": user_id,
                    "created_at": bill_date,
                    "updated_at": now,
                })
                bill_count += 1

        # Business Expenses (6 months)
        for m_idx in range(6, -1, -1):
            base_date = now - relativedelta(months=m_idx)
            for cat, desc, v_name, base_amt, variance in EXPENSE_TEMPLATES:
                amt = base_amt + random.randint(-variance, variance) if variance else base_amt
                gst_amt = round(amt * 0.18, 2)
                day = min(random.randint(1, 28), 28)
                e_date = base_date.replace(day=day)

                await db.biz_expenses.insert_one({
                    "org_id": org_id,
                    "date": e_date,
                    "category": cat,
                    "description": desc,
                    "amount": float(amt),
                    "gst_amount": gst_amt,
                    "net_amount": round(float(amt) - gst_amt, 2),
                    "payment_method": "BANK_TRANSFER",
                    "vendor_id": None,
                    "vendor_name": v_name,
                    "expense_account_code": "5200",
                    "bank_account_code": "1102",
                    "notes": "Monthly recurring business expense",
                    "tags": ["operations"],
                    "approval_status": "APPROVED",
                    "approved_by": user_id,
                    "approved_at": e_date + timedelta(days=1),
                    "created_by": user_id,
                    "created_at": e_date,
                    "updated_at": e_date,
                })

        # One large ML Anomaly expense
        await db.biz_expenses.insert_one({
            "org_id": org_id,
            "date": now - timedelta(days=5),
            "category": "MARKETING",
            "description": "Emergency influencer campaign & global tech conference",
            "amount": 350000.0,
            "gst_amount": 63000.0,
            "net_amount": 287000.0,
            "payment_method": "BANK_TRANSFER",
            "vendor_name": "SocialBuzz Media",
            "expense_account_code": "5205",
            "bank_account_code": "1102",
            "notes": "High expenditure product launch event",
            "tags": ["marketing", "anomaly"],
            "approval_status": "APPROVED",
            "approved_by": user_id,
            "approved_at": now - timedelta(days=4),
            "created_by": user_id,
            "created_at": now - timedelta(days=5),
            "updated_at": now - timedelta(days=5),
        })

        # Employees
        emp_ids = []
        for i, emp in enumerate(EMPLOYEES_DATA):
            emp_code = f"EMP-{i + 1:04d}"
            e_res = await db.employees.insert_one({
                "org_id": org_id,
                "employee_code": emp_code,
                "first_name": emp["first_name"],
                "last_name": emp["last_name"],
                "full_name": f"{emp['first_name']} {emp['last_name']}",
                "email": f"{emp['first_name'].lower()}.{emp['last_name'].lower()}@technova.io",
                "phone": f"+91-9{random.randint(100000000, 999999999)}",
                "designation": emp["designation"],
                "department": emp["department"],
                "employment_type": "FULL_TIME",
                "status": "ACTIVE",
                "date_of_joining": now - timedelta(days=random.randint(100, 500)),
                "date_of_birth": datetime(1990, 5, 20),
                "pan_number": f"ABCDE{random.randint(1000, 9999)}F",
                "bank_name": "HDFC Bank",
                "bank_account_number": f"50{random.randint(100000000, 999999999)}",
                "ifsc_code": "HDFC0001234",
                "basic_salary": float(emp["basic"]),
                "hra": float(emp["hra"]),
                "special_allowance": float(emp["special"]),
                "other_allowances": 5000.0,
                "pf_applicable": True,
                "esic_applicable": False,
                "tds_monthly": round(emp["basic"] * 0.05, 2),
                "professional_tax": 200.0,
                "created_by": user_id,
                "created_at": now - timedelta(days=180),
                "updated_at": now,
            })
            emp_ids.append(str(e_res.inserted_id))

        # Payroll Runs (last 3 months)
        for m_idx in range(3, 0, -1):
            p_date = now - relativedelta(months=m_idx)
            p_year = p_date.year
            p_month = p_date.month
            lbl = f"{p_date.strftime('%B')} {p_year}"

            items = []
            tot_gross = 0.0
            tot_net = 0.0
            tot_pf = 0.0
            tot_tds = 0.0
            for emp_id, emp in zip(emp_ids, EMPLOYEES_DATA):
                gross = emp["basic"] + emp["hra"] + emp["special"] + 5000.0
                pf_emp = round(min(emp["basic"], 15000) * 0.12, 2)
                tds = round(emp["basic"] * 0.05, 2)
                net = gross - (pf_emp + tds + 200.0)
                tot_gross += gross
                tot_net += net
                tot_pf += pf_emp
                tot_tds += tds
                items.append({
                    "employee_id": emp_id,
                    "employee_code": f"EMP-{emp_ids.index(emp_id) + 1:04d}",
                    "full_name": f"{emp['first_name']} {emp['last_name']}",
                    "designation": emp["designation"],
                    "department": emp["department"],
                    "gross_salary": gross,
                    "net_salary": net,
                    "total_deductions": pf_emp + tds + 200.0,
                })

            await db.payroll_runs.insert_one({
                "org_id": org_id,
                "period_year": p_year,
                "period_month": p_month,
                "period_label": lbl,
                "payment_date": datetime(p_year, p_month, 28),
                "status": "PAID",
                "employee_count": len(items),
                "items": items,
                "totals": {
                    "gross": round(tot_gross, 2),
                    "net_salary": round(tot_net, 2),
                    "pf_employee": round(tot_pf, 2),
                    "tds": round(tot_tds, 2),
                },
                "notes": f"Monthly payroll approved — {lbl}",
                "approved_by": user_id,
                "approved_at": datetime(p_year, p_month, 27),
                "created_by": user_id,
                "created_at": datetime(p_year, p_month, 25),
                "updated_at": now,
            })

        # Budgets
        budgets = [
            ("SOFTWARE", 120000.0, 95000.0),
            ("RENT", 120000.0, 120000.0),
            ("MARKETING", 80000.0, 72000.0),
            ("TRAVEL", 40000.0, 25000.0),
            ("MEALS", 15000.0, 8000.0),
        ]
        for cat, limit_amt, spend in budgets:
            await db.biz_budgets.insert_one({
                "org_id": org_id,
                "category": cat,
                "amount": limit_amt,
                "period": "MONTHLY",
                "current_spend": spend,
                "utilization_pct": round((spend / limit_amt) * 100, 1),
                "created_by": user_id,
                "created_at": now,
                "updated_at": now,
            })

        # Anomalies
        await db.anomalies.insert_many([
            {
                "org_id": org_id,
                "expense_id": "demo_anomaly_1",
                "date": now - timedelta(days=5),
                "amount": 350000.0,
                "category": "MARKETING",
                "description": "Emergency influencer campaign & global tech conference",
                "z_score": 3.8,
                "severity": "HIGH",
                "reason": "This MARKETING expense (₹3,50,000) is 4.2 standard deviations above the 6-month average (₹38,000).",
                "is_resolved": False,
                "detected_at": now - timedelta(days=4),
            },
            {
                "org_id": org_id,
                "expense_id": "demo_anomaly_2",
                "date": now - timedelta(days=18),
                "amount": 95000.0,
                "category": "SOFTWARE",
                "description": "Specialized AI inference accelerator license",
                "z_score": 2.9,
                "severity": "MEDIUM",
                "reason": "This SOFTWARE expense (₹95,000) exceeds typical monthly software subscriptions range.",
                "is_resolved": False,
                "detected_at": now - timedelta(days=17),
            },
        ])

        # Notifications
        await db.notifications.insert_many([
            {
                "org_id": org_id,
                "title": "GSTR-3B Filing Reminder",
                "message": "Monthly GSTR-3B return for the previous tax period is due by the 20th. Input ITC eligible: ₹1,42,800.",
                "severity": "WARNING",
                "link": "/business/gst",
                "is_read": False,
                "created_at": now - timedelta(hours=3),
            },
            {
                "org_id": org_id,
                "title": "High Value Expense Flagged",
                "message": "Marketing spend of ₹3,50,000 was flagged as an anomaly by ML detector.",
                "severity": "CRITICAL",
                "link": "/business/intelligence",
                "is_read": False,
                "created_at": now - timedelta(days=4),
            },
            {
                "org_id": org_id,
                "title": "Payroll Disbursed",
                "message": "Monthly salary disbursement of ₹12,40,000 for 10 employees processed successfully.",
                "severity": "INFO",
                "link": "/business/payroll",
                "is_read": True,
                "created_at": now - timedelta(days=12),
            },
        ])

        # AI CFO Summary
        await db.biz_ai_summaries.insert_one({
            "org_id": org_id,
            "revenue": 580000.0,
            "expenses": 320000.0,
            "net_profit": 260000.0,
            "cash_balance": 4200000.0,
            "runway_months": 18.5,
            "key_insights": [
                "Healthy operating margin of 44.8% driven by high SaaS recurring revenue.",
                "Strong cash reserve of ₹42.0 Lakhs gives an estimated 18.5 months of comfortable runway.",
                "Accounts receivable collection cycle is stable at 34 days.",
            ],
            "risks": [
                "Single spike in marketing expense (₹3.5L) this month requires tracking conversion ROI.",
                "Upcoming corporate advance tax instalment due in the next calendar quarter.",
            ],
            "recommended_actions": [
                "Follow up on overdue invoices for FinServ Analytics to maintain cash flow velocity.",
                "Review software subscription licenses to eliminate unused cloud seats before next renewal.",
            ],
            "generated_at": now,
        })

        print("✅ Business data (TechNova Solutions) seeded successfully")


if __name__ == "__main__":
    from app.database import connect_to_mongodb, get_db
    async def main():
        await connect_to_mongodb()
        await seed_all_demo_data(get_db())
    asyncio.run(main())
