"""Pydantic schemas for API requests and responses."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# Action schemas
class ActionCreate(BaseModel):
    """Schema for creating an action."""

    skill: str
    action_type: str
    params: dict[str, Any] | None = None


class ActionRead(BaseModel):
    """Schema for reading an action."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    skill: str
    action_type: str
    params: dict[str, Any] | None
    result: dict[str, Any] | None
    success: bool
    profit: Decimal | None
    gas_cost: Decimal | None
    error: str | None
    tx_hash: str | None
    chain: str | None
    created_at: datetime


# Contract schemas
class ContractCreate(BaseModel):
    """Schema for creating a contract."""

    address: str = Field(..., min_length=42, max_length=42)
    chain: str
    name: str | None = None
    has_bounty: bool = False
    bounty_platform: str | None = None


class ContractRead(BaseModel):
    """Schema for reading a contract."""

    model_config = ConfigDict(from_attributes=True)

    address: str
    chain: str
    name: str | None
    has_bounty: bool
    bounty_platform: str | None
    analyzed: bool
    risk_level: str | None
    created_at: datetime
    analyzed_at: datetime | None


# Earning schemas
class EarningCreate(BaseModel):
    """Schema for creating an earning."""

    skill: str
    amount: Decimal
    token: str
    chain: str
    tx_hash: str | None = None
    action_id: UUID | None = None


class EarningRead(BaseModel):
    """Schema for reading an earning."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    skill: str
    amount: Decimal
    token: str
    chain: str
    tx_hash: str | None
    action_id: UUID | None
    created_at: datetime


# Finding schemas
class FindingCreate(BaseModel):
    """Schema for creating a finding."""

    contract_address: str
    severity: str
    vulnerability_type: str
    description: str | None = None
    recommendation: str | None = None
    location: str | None = None


class FindingRead(BaseModel):
    """Schema for reading a finding."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    contract_address: str
    severity: str
    vulnerability_type: str
    description: str | None
    recommendation: str | None
    location: str | None
    submitted: bool
    submission_id: str | None
    submission_platform: str | None
    reward: Decimal | None
    created_at: datetime


# Signal schemas
class SignalCreate(BaseModel):
    """Schema for creating a signal."""

    signal_type: str
    token: str
    chain: str
    confidence: str
    time_horizon: str
    reasoning: str | None = None
    source_data: dict[str, Any] | None = None


class SignalRead(BaseModel):
    """Schema for reading a signal."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    signal_type: str
    token: str
    chain: str
    confidence: str
    time_horizon: str
    reasoning: str | None
    source_data: dict[str, Any] | None
    published: bool
    published_at: datetime | None
    created_at: datetime


# API response schemas
class AgentStatusResponse(BaseModel):
    """Response schema for agent status."""

    status: str
    wallet_address: str
    skills: list[str]
    action_count: int
    memory_count: int
    scheduler_stats: dict[str, Any]


class WalletBalanceResponse(BaseModel):
    """Response schema for wallet balance."""

    address: str
    chain: str
    balances: dict[str, str]


class SkillStatusResponse(BaseModel):
    """Response schema for skill status."""

    name: str
    description: str
    initialized: bool
    context: str | None = None


class SkillExecuteRequest(BaseModel):
    """Request schema for executing a skill."""

    action: str
    params: dict[str, Any] = Field(default_factory=dict)


class SkillExecuteResponse(BaseModel):
    """Response schema for skill execution."""

    success: bool
    skill: str
    action: str
    result: dict[str, Any] | None = None
    error: str | None = None


class EarningsReportResponse(BaseModel):
    """Response schema for earnings report."""

    total_usd: Decimal
    by_skill: dict[str, Decimal]
    by_chain: dict[str, Decimal]
    period_start: datetime
    period_end: datetime
    transaction_count: int
    gas_spent_usd: Decimal
    net_profit_usd: Decimal


class MetricsResponse(BaseModel):
    """Response schema for metrics."""

    total_actions: int
    successful_actions: int
    failed_actions: int
    total_earnings_usd: Decimal
    total_gas_spent_usd: Decimal
    net_profit_usd: Decimal
    actions_by_skill: dict[str, int]
    earnings_by_skill: dict[str, Decimal]


class HealthResponse(BaseModel):
    """Response schema for health check."""

    status: str
    version: str
    uptime_seconds: float
    database: str
    redis: str
