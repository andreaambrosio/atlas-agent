"""LLM interface for ATLAS agent."""

import json
from abc import ABC, abstractmethod
from typing import Any

import anthropic
import openai
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


class BaseLLM(ABC):
    """Base class for LLM providers."""

    @abstractmethod
    async def complete(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """Generate a completion for the given prompt."""
        pass

    @abstractmethod
    async def complete_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Generate a JSON completion for the given prompt."""
        pass


class OpenAILLM(BaseLLM):
    """OpenAI LLM implementation."""

    def __init__(self, api_key: str, model: str = "gpt-4-turbo-preview"):
        self.client = openai.AsyncOpenAI(api_key=api_key)
        self.model = model

    async def complete(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """Generate a completion using OpenAI."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    async def complete_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Generate a JSON completion using OpenAI."""
        json_system = (system or "") + "\nRespond only with valid JSON."
        response = await self.complete(
            prompt=prompt,
            system=json_system,
            temperature=temperature,
        )
        # Clean up response if wrapped in markdown
        cleaned = response.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        return json.loads(cleaned.strip())


class AnthropicLLM(BaseLLM):
    """Anthropic LLM implementation."""

    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229"):
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
        self.model = model

    async def complete(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """Generate a completion using Anthropic."""
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system or "",
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text

    async def complete_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Generate a JSON completion using Anthropic."""
        json_system = (system or "") + "\nRespond only with valid JSON."
        response = await self.complete(
            prompt=prompt,
            system=json_system,
            temperature=temperature,
        )
        # Clean up response if wrapped in markdown
        cleaned = response.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        return json.loads(cleaned.strip())


class LLMInterface:
    """Unified LLM interface that supports multiple providers."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._llm: BaseLLM | None = None

    @property
    def llm(self) -> BaseLLM:
        """Get the configured LLM instance."""
        if self._llm is None:
            if self.settings.llm_provider == "openai":
                self._llm = OpenAILLM(
                    api_key=self.settings.openai_api_key,
                    model=self.settings.llm_model,
                )
            elif self.settings.llm_provider == "anthropic":
                self._llm = AnthropicLLM(
                    api_key=self.settings.anthropic_api_key,
                    model=self.settings.llm_model,
                )
            else:
                raise ValueError(f"Unknown LLM provider: {self.settings.llm_provider}")
        return self._llm

    async def complete(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """Generate a completion."""
        logger.debug("llm_complete", prompt_length=len(prompt))
        return await self.llm.complete(
            prompt=prompt,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    async def complete_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """Generate a JSON completion."""
        logger.debug("llm_complete_json", prompt_length=len(prompt))
        return await self.llm.complete_json(
            prompt=prompt,
            system=system,
            temperature=temperature,
        )

    async def decide_action(
        self,
        context: str,
        available_actions: list[str],
    ) -> dict[str, Any]:
        """Use LLM to decide next action based on context."""
        system = """You are an autonomous trading agent. Based on the context provided,
decide the best next action to take. Consider profitability, risk, and urgency.

Respond with JSON:
{
    "action": "action_name",
    "reason": "brief explanation",
    "params": {},
    "priority": "high|medium|low",
    "confidence": 0.0-1.0
}"""

        prompt = f"""Current context:
{context}

Available actions:
{json.dumps(available_actions, indent=2)}

What action should the agent take next?"""

        return await self.complete_json(prompt=prompt, system=system)

    async def analyze_contract(
        self,
        source_code: str,
        contract_name: str,
    ) -> dict[str, Any]:
        """Analyze a smart contract for vulnerabilities."""
        system = """You are an expert smart contract security auditor.
Analyze the provided contract for vulnerabilities including:
- Reentrancy attacks
- Integer overflow/underflow
- Access control issues
- Flash loan vulnerabilities
- Price manipulation risks
- Logic errors

Respond with JSON:
{
    "vulnerabilities": [
        {
            "type": "vulnerability_type",
            "severity": "critical|high|medium|low|info",
            "location": "function or line description",
            "description": "detailed description",
            "recommendation": "how to fix"
        }
    ],
    "overall_risk": "critical|high|medium|low",
    "summary": "brief summary"
}"""

        prompt = f"""Contract Name: {contract_name}

Source Code:
```solidity
{source_code}
```

Analyze this contract for security vulnerabilities."""

        return await self.complete_json(prompt=prompt, system=system)

    async def generate_alpha_signal(
        self,
        whale_moves: list[dict],
        market_context: str,
    ) -> dict[str, Any]:
        """Generate an alpha signal from on-chain data."""
        system = """You are an on-chain alpha researcher.
Analyze whale movements and market context to generate actionable trading signals.

Respond with JSON:
{
    "signal_type": "buy|sell|neutral",
    "token": "token symbol or address",
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation",
    "time_horizon": "short|medium|long",
    "risk_level": "low|medium|high"
}"""

        prompt = f"""Whale Movements:
{json.dumps(whale_moves, indent=2)}

Market Context:
{market_context}

Generate a trading signal based on this data."""

        return await self.complete_json(prompt=prompt, system=system)
