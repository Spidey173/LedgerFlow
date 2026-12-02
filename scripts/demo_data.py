"""Explicit Demo Demonstration Data (Used ONLY when DEMO_MODE=true)."""

DEMO_KPIS = {
    "total_customers": 55050,
    "total_accounts": 87177,
    "total_deposits": 3988526118.95,
    "total_active_loans": 13098,
    "active_loan_portfolio": 5462884935.72,
    "active_cards": 48143,
    "lifetime_transactions": 1835551,
    "lifetime_card_transactions": 2521980,
    "total_fraud_transactions": 12634,
}

DEMO_SEGMENTS = [
    {"customer_segment": "Premium / Low Risk", "count": 5058},
    {"customer_segment": "Standard / Moderate Risk", "count": 15121},
    {"customer_segment": "Subprime / High Risk", "count": 34871},
]

DEMO_CUSTOMERS = [
    {"customer_id": 101, "name": "Jane Doe", "gender": "Female", "date_of_birth": "1990-04-12", "city": "New York", "state": "NY", "email": "jane.doe@example.com", "occupation": "Software Engineer", "annual_income": 85000.0, "credit_score": 720, "customer_segment": "Premium / Low Risk"},
    {"customer_id": 102, "name": "Alexander Smith", "gender": "Male", "date_of_birth": "1985-08-22", "city": "Chicago", "state": "IL", "email": "a.smith@example.com", "occupation": "Financial Analyst", "annual_income": 95000.0, "credit_score": 765, "customer_segment": "Premium / Low Risk"},
    {"customer_id": 103, "name": "Maria Garcia", "gender": "Female", "date_of_birth": "1993-11-05", "city": "Austin", "state": "TX", "email": "m.garcia@example.com", "occupation": "Marketing Director", "annual_income": 68000.0, "credit_score": 680, "customer_segment": "Standard / Moderate Risk"},
    {"customer_id": 104, "name": "David Chen", "gender": "Male", "date_of_birth": "1988-02-18", "city": "San Francisco", "state": "CA", "email": "d.chen@example.com", "occupation": "Data Architect", "annual_income": 125000.0, "credit_score": 790, "customer_segment": "Premium / Low Risk"},
    {"customer_id": 105, "name": "Sarah Jenkins", "gender": "Female", "date_of_birth": "1996-07-30", "city": "Seattle", "state": "WA", "email": "s.jenkins@example.com", "occupation": "Product Manager", "annual_income": 58000.0, "credit_score": 640, "customer_segment": "Subprime / High Risk"},
]

DEMO_ACCOUNTS = [
    {"account_id": 1001, "customer_id": 101, "branch_id": 1, "account_type": "Savings", "balance": 15450.50, "open_date": "2020-03-15", "status": "Active"},
    {"account_id": 1002, "customer_id": 101, "branch_id": 1, "account_type": "Current", "balance": 4820.00, "open_date": "2021-06-20", "status": "Active"},
    {"account_id": 1003, "customer_id": 102, "branch_id": 2, "account_type": "Salary", "balance": 28900.75, "open_date": "2019-11-01", "status": "Active"},
    {"account_id": 1004, "customer_id": 103, "branch_id": 3, "account_type": "Savings", "balance": 12400.00, "open_date": "2022-01-10", "status": "Active"},
    {"account_id": 1005, "customer_id": 104, "branch_id": 1, "account_type": "Fixed Deposit", "balance": 75000.00, "open_date": "2020-08-14", "status": "Active"},
]

DEMO_TRANSACTIONS = [
    {"transaction_id": 5001, "account_id": 1001, "txn_date": "2026-03-15 14:22:00", "txn_type": "Deposit", "amount": 1500.0, "channel": "Mobile App", "merchant_category": "Direct Deposit"},
    {"transaction_id": 5002, "account_id": 1001, "txn_date": "2026-03-16 09:15:00", "txn_type": "Withdrawal", "amount": 120.0, "channel": "ATM", "merchant_category": "Cash Withdrawal"},
    {"transaction_id": 5003, "account_id": 1001, "txn_date": "2026-03-17 19:40:00", "txn_type": "Transfer Out", "amount": 350.0, "channel": "UPI", "merchant_category": "Peer-to-Peer Transfer"},
    {"transaction_id": 5004, "account_id": 1002, "txn_date": "2026-03-18 11:05:00", "txn_type": "Deposit", "amount": 2500.0, "channel": "Online Banking", "merchant_category": "Salary Credit"},
    {"transaction_id": 5005, "account_id": 1003, "txn_date": "2026-03-19 16:30:00", "txn_type": "Fee Debit", "amount": 15.0, "channel": "Branch", "merchant_category": "Account Maintenance"},
]

DEMO_LOANS = [
    {"loan_id": 201, "customer_id": 101, "branch_id": 1, "loan_type": "Home Loan", "loan_amount": 250000.0, "interest_rate": 6.5, "term_months": 180, "start_date": "2024-01-10", "status": "Active"},
    {"loan_id": 202, "customer_id": 102, "branch_id": 2, "loan_type": "Auto Loan", "loan_amount": 32000.0, "interest_rate": 5.8, "term_months": 60, "start_date": "2023-05-15", "status": "Active"},
    {"loan_id": 203, "customer_id": 104, "branch_id": 1, "loan_type": "Personal Loan", "loan_amount": 15000.0, "interest_rate": 9.2, "term_months": 36, "start_date": "2025-02-01", "status": "Active"},
]

DEMO_CARDS = [
    {"card_id": 301, "customer_id": 101, "account_id": 1001, "card_type": "Credit - Platinum", "issue_date": "2023-01-01", "expiry_date": "2028-01-01", "credit_limit": 10000.0, "status": "Active"},
    {"card_id": 302, "customer_id": 101, "account_id": 1002, "card_type": "Debit", "issue_date": "2022-06-15", "expiry_date": "2027-06-15", "credit_limit": 0.0, "status": "Active"},
    {"card_id": 303, "customer_id": 102, "account_id": 1003, "card_type": "Credit - Gold", "issue_date": "2023-09-10", "expiry_date": "2028-09-10", "credit_limit": 7500.0, "status": "Active"},
]

DEMO_C360 = [
    {
        "customer_id": 101,
        "name": "Jane Doe",
        "annual_income": 85000.0,
        "credit_score": 720,
        "total_accounts": 2,
        "total_deposit_balance": 20270.50,
        "total_loans": 1,
        "active_loan_amount": 250000.0,
        "total_cards": 2,
        "total_credit_limit": 10000.0,
        "lifetime_transactions": 34,
        "lifetime_transaction_volume": 12850.0,
        "customer_segment": "Premium / Low Risk",
    },
    {
        "customer_id": 102,
        "name": "Alexander Smith",
        "annual_income": 95000.0,
        "credit_score": 765,
        "total_accounts": 1,
        "total_deposit_balance": 28900.75,
        "total_loans": 1,
        "active_loan_amount": 32000.0,
        "total_cards": 1,
        "total_credit_limit": 7500.0,
        "lifetime_transactions": 28,
        "lifetime_transaction_volume": 14200.0,
        "customer_segment": "Premium / Low Risk",
    },
]
