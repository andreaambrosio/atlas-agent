"""Notification service for alerts and updates."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


class NotificationLevel(Enum):
    """Notification severity levels."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class NotificationChannel(Enum):
    """Available notification channels."""

    TELEGRAM = "telegram"
    DISCORD = "discord"
    EMAIL = "email"


@dataclass
class Notification:
    """A notification to be sent."""

    title: str
    message: str
    level: NotificationLevel = NotificationLevel.INFO
    data: dict[str, Any] | None = None
    timestamp: datetime | None = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()


class NotificationService:
    """Service for sending notifications."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    async def send(
        self,
        notification: Notification,
        channels: list[NotificationChannel] | None = None,
    ) -> dict[str, bool]:
        """Send notification to specified channels."""
        if channels is None:
            channels = [NotificationChannel.TELEGRAM]

        results = {}

        for channel in channels:
            try:
                if channel == NotificationChannel.TELEGRAM:
                    success = await self._send_telegram(notification)
                elif channel == NotificationChannel.DISCORD:
                    success = await self._send_discord(notification)
                else:
                    success = False

                results[channel.value] = success

            except Exception as e:
                logger.error(
                    "notification_error",
                    channel=channel.value,
                    error=str(e),
                )
                results[channel.value] = False

        return results

    async def _send_telegram(self, notification: Notification) -> bool:
        """Send notification via Telegram."""
        if not self.settings.telegram_bot_token or not self.settings.telegram_channel_id:
            return False

        # Format message with level emoji
        level_emoji = {
            NotificationLevel.INFO: "ℹ️",
            NotificationLevel.WARNING: "⚠️",
            NotificationLevel.ERROR: "❌",
            NotificationLevel.CRITICAL: "🚨",
        }

        message = f"{level_emoji[notification.level]} *{notification.title}*\n\n{notification.message}"

        if notification.timestamp:
            message += f"\n\n_{notification.timestamp.strftime('%Y-%m-%d %H:%M UTC')}_"

        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": self.settings.telegram_channel_id,
            "text": message,
            "parse_mode": "Markdown",
        }

        try:
            response = await self._http_client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get("ok", False)
        except Exception as e:
            logger.error("telegram_error", error=str(e))
            return False

    async def _send_discord(self, notification: Notification) -> bool:
        """Send notification via Discord webhook."""
        # Would require webhook URL in settings
        # Placeholder implementation
        return False

    async def notify_agent_started(self, wallet_address: str) -> None:
        """Send notification that agent has started."""
        await self.send(
            Notification(
                title="ATLAS Agent Started",
                message=f"Agent is now running.\nWallet: `{wallet_address}`",
                level=NotificationLevel.INFO,
            )
        )

    async def notify_agent_stopped(self) -> None:
        """Send notification that agent has stopped."""
        await self.send(
            Notification(
                title="ATLAS Agent Stopped",
                message="Agent has been stopped.",
                level=NotificationLevel.WARNING,
            )
        )

    async def notify_error(self, error: str, context: str = "") -> None:
        """Send error notification."""
        message = f"Error: {error}"
        if context:
            message += f"\nContext: {context}"

        await self.send(
            Notification(
                title="ATLAS Agent Error",
                message=message,
                level=NotificationLevel.ERROR,
            )
        )

    async def notify_profit(
        self,
        skill: str,
        amount: float,
        token: str = "USD",
    ) -> None:
        """Send profit notification."""
        await self.send(
            Notification(
                title="Profit Earned",
                message=f"Skill: {skill}\nAmount: {amount:.2f} {token}",
                level=NotificationLevel.INFO,
            )
        )

    async def notify_opportunity(
        self,
        opportunity_type: str,
        details: str,
    ) -> None:
        """Send opportunity notification."""
        await self.send(
            Notification(
                title=f"Opportunity: {opportunity_type}",
                message=details,
                level=NotificationLevel.INFO,
            )
        )
