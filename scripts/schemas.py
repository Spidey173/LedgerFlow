"""Strict Pydantic response schemas for LedgerFlow FastAPI endpoints."""

from datetime import date, datetime
from decimal import Decimal
from typing import Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel

T = TypeVar("T")


class CustomerRecord(BaseModel):
    customer_id: int
    name: str
    gender: Optional[str] = None
    date_of_birth: Optional[Union[date, str]] = None
    city: Optional[str] = None
    state: Optional[str] = None
    phone: Optional[str] = None
    email: str
    occupation: Optional[str] = None
    annual_income: Decimal
    credit_score: int
    join_date: Optional[Union[date, str]] = None
    customer_segment: Optional[str] = None


class AccountRecord(BaseModel):
    account_id: int
    customer_id: int
    branch_id: int
    account_type: str
    balance: Decimal
    open_date: Optional[Union[date, str]] = None
    status: str


class TransactionRecord(BaseModel):
    transaction_id: int
    account_id: int
    txn_date: Union[datetime, date, str]
    txn_type: str
    amount: Decimal
    channel: Optional[str] = None
    merchant_category: Optional[str] = None


class LoanRecord(BaseModel):
    loan_id: int
    customer_id: int
    branch_id: int
    loan_type: str
    loan_amount: Decimal
    interest_rate: Decimal
    term_months: int
    start_date: Union[date, str]
    status: str


class CardRecord(BaseModel):
    card_id: int
    customer_id: int
    account_id: int
    card_type: str
    issue_date: Union[date, str]
    expiry_date: Union[date, str]
    credit_limit: Decimal
    status: str


class Customer360Record(BaseModel):
    customer_id: int
    name: str
    gender: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    email: Optional[str] = None
    occupation: Optional[str] = None
    annual_income: Decimal
    credit_score: int
    join_date: Optional[Union[date, str]] = None
    total_accounts: int
    total_deposit_balance: Decimal
    total_loans: int
    active_loan_amount: Decimal
    total_cards: int
    total_credit_limit: Decimal
    lifetime_transactions: int
    lifetime_transaction_volume: Decimal
    customer_segment: str


class PaginatedResponse(BaseModel, Generic[T]):
    total: int
    data: List[T]
    source: str
    limit: int
    offset: int


class CustomerDetailResponse(BaseModel):
    customer: Optional[CustomerRecord] = None
    customer_360: Optional[Customer360Record] = None
    accounts: List[AccountRecord]
    loans: List[LoanRecord]
    cards: List[CardRecord]
    source: str


class DashboardKPIs(BaseModel):
    total_customers: int
    total_accounts: int
    total_deposits: Optional[Decimal] = None
    total_active_loans: int
    active_loan_portfolio: Optional[Decimal] = None
    active_cards: int
    lifetime_transactions: int
    lifetime_card_transactions: int
    total_fraud_transactions: Optional[int] = None


class CustomerSegmentCount(BaseModel):
    customer_segment: str
    count: int


class DashboardSummaryResponse(BaseModel):
    kpis: DashboardKPIs
    customer_segments: List[CustomerSegmentCount]
    source: str


class TableCountMetric(BaseModel):
    table: str
    label: str
    rows: int


class ChannelMetric(BaseModel):
    channel: str
    count: int
    volume: Decimal


class PipelineRunMetric(BaseModel):
    run_id: int
    timestamp: str
    dataset_size: int
    git_sha: Optional[str] = None


class AccountTypeAggregate(BaseModel):
    account_type: str
    account_count: int
    total_balance: Decimal


class LoanTypeAggregate(BaseModel):
    loan_type: str
    status: str
    loan_count: int
    total_principal: Decimal
    avg_rate: Decimal


class FraudCategoryAggregate(BaseModel):
    merchant_category: str
    fraud_count: int
    fraud_volume: Decimal


class BranchStateAggregate(BaseModel):
    state: str
    branch_count: int


class DashboardAggregates(BaseModel):
    accounts_by_type: List[AccountTypeAggregate]
    loans_by_type: List[LoanTypeAggregate]
    fraud_by_category: List[FraudCategoryAggregate]
    branches_by_state: List[BranchStateAggregate]


class DashboardMetricsResponse(BaseModel):
    available: bool
    active_schema: str
    kpis: DashboardKPIs
    table_counts: List[TableCountMetric]
    customer_segments: List[CustomerSegmentCount]
    channel_breakdown: List[ChannelMetric]
    pipeline_run: Optional[PipelineRunMetric] = None
    pipeline_runs: List[PipelineRunMetric]
    aggregates: DashboardAggregates
