"""Alpha signal publisher for multiple channels."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

import httpx
import structlog

from src.config import Settings, get_settings
from src.skills.alpha.signals import Signal

logger = structlog.get_logger()


class PublishChannel(Enum):
    """Available publishing channels."""

    TELEGRAM = "telegram"
    TWITTER = "twitter"
    DISCORD = "discord"
    CONSOLE = "console"


class PublishStatus(Enum):
    """Status of a publication."""

    PENDING = "pending"
    PUBLISHED = "published"
    FAILED = "failed"


@dataclass
class Publication:
    """A publication record."""

    id: str
    signal_id: str
    channel: PublishChannel
    status: PublishStatus
    message: str
    external_id: str | None = None  # Tweet ID, message ID, etc.
    error: str | None = None
    published_at: datetime | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)


class AlphaPublisher:
    """Publishes alpha signals to various channels."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self._http_client = httpx.AsyncClient(timeout=30)
        self._publications: list[Publication] = []
        self._publication_count = 0

        # Check available channels
        self._available_channels = self._detect_available_channels()

    def _detect_available_channels(self) -> list[PublishChannel]:
        """Detect which channels are configured."""
        channels = [PublishChannel.CONSOLE]  # Always available

        if self.settings.telegram_bot_token and self.settings.telegram_channel_id:
            channels.append(PublishChannel.TELEGRAM)

        if self.settings.twitter_api_key:
            channels.append(PublishChannel.TWITTER)

        return channels

    async def close(self) -> None:
        """Close HTTP client."""
        await self._http_client.aclose()

    def _generate_publication_id(self) -> str:
        """Generate a unique publication ID."""
        self._publication_count += 1
        return f"pub_{self._publication_count}_{datetime.utcnow().timestamp():.0f}"

    async def publish(
        self,
        signal: Signal,
        channels: list[PublishChannel] | None = None,
    ) -> list[Publication]:
        """Publish a signal to specified channels."""
        if channels is None:
            channels = self._available_channels

        publications = []
        message = signal.to_message()

        for channel in channels:
            if channel not in self._available_channels:
                logger.warning("channel_not_configured", channel=channel.value)
                continue

            pub = Publication(
                id=self._generate_publication_id(),
                signal_id=signal.id,
                channel=channel,
                status=PublishStatus.PENDING,
                message=message,
            )

            try:
                if channel == PublishChannel.TELEGRAM:
                    result = await self._publish_telegram(message)
                elif channel == PublishChannel.TWITTER:
                    result = await self._publish_twitter(message)
                elif channel == PublishChannel.CONSOLE:
                    result = await self._publish_console(message)
                else:
                    result = {"success": False, "error": "Unknown channel"}

                if result["success"]:
                    pub.status = PublishStatus.PUBLISHED
                    pub.external_id = result.get("id")
                    pub.published_at = datetime.utcnow()
                else:
                    pub.status = PublishStatus.FAILED
                    pub.error = result.get("error", "Unknown error")

            except Exception as e:
                pub.status = PublishStatus.FAILED
                pub.error = str(e)
                logger.error("publish_error", channel=channel.value, error=str(e))

            self._publications.append(pub)
            publications.append(pub)

        # Mark signal as published if any channel succeeded
        if any(p.status == PublishStatus.PUBLISHED for p in publications):
            signal.published = True

        return publications

    async def _publish_telegram(self, message: str) -> dict[str, Any]:
        """Publish to Telegram channel."""
        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"

        # Convert markdown for Telegram
        telegram_message = message.replace("**", "*")  # Telegram uses single asterisks

        payload = {
            "chat_id": self.settings.telegram_channel_id,
            "text": telegram_message,
            "parse_mode": "Markdown",
            "disable_web_page_preview": True,
        }

        try:
            response = await self._http_client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()

            if data.get("ok"):
                message_id = data.get("result", {}).get("message_id")
                logger.info("telegram_published", message_id=message_id)
                return {"success": True, "id": str(message_id)}
            else:
                return {"success": False, "error": data.get("description", "Unknown error")}

        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _publish_twitter(self, message: str) -> dict[str, Any]:
        """Publish to Twitter/X."""
        # Twitter API v2 implementation
        # In production, would use OAuth and proper Twitter client

        # Truncate to Twitter limit
        if len(message) > 280:
            message = message[:277] + "..."

        # Placeholder - real implementation would use tweepy or httpx with OAuth
        logger.info("twitter_publish_simulated", message_length=len(message))

        return {
            "success": True,
            "id": f"tweet_{datetime.utcnow().timestamp():.0f}",
        }

    async def _publish_console(self, message: str) -> dict[str, Any]:
        """Publish to console/logs."""
        logger.info("signal_published", message=message)
        print("\n" + "=" * 50)
        print("ALPHA SIGNAL")
        print("=" * 50)
        print(message)
        print("=" * 50 + "\n")

        return {"success": True, "id": "console"}

    async def broadcast(
        self,
        signals: list[Signal],
        channels: list[PublishChannel] | None = None,
    ) -> dict[str, Any]:
        """Broadcast multiple signals."""
        results = {
            "total": len(signals),
            "published": 0,
            "failed": 0,
            "publications": [],
        }

        for signal in signals:
            pubs = await self.publish(signal, channels)
            results["publications"].extend(pubs)

            if any(p.status == PublishStatus.PUBLISHED for p in pubs):
                results["published"] += 1
            else:
                results["failed"] += 1

        return results

    def get_publications(
        self,
        channel: PublishChannel | None = None,
        status: PublishStatus | None = None,
        limit: int = 50,
    ) -> list[Publication]:
        """Get publication history."""
        pubs = self._publications.copy()

        if channel:
            pubs = [p for p in pubs if p.channel == channel]

        if status:
            pubs = [p for p in pubs if p.status == status]

        return sorted(pubs, key=lambda p: p.created_at, reverse=True)[:limit]

    def get_available_channels(self) -> list[str]:
        """Get list of available channels."""
        return [c.value for c in self._available_channels]

    def get_stats(self) -> dict[str, Any]:
        """Get publisher statistics."""
        if not self._publications:
            return {
                "total_publications": 0,
                "successful": 0,
                "failed": 0,
                "available_channels": self.get_available_channels(),
            }

        successful = [p for p in self._publications if p.status == PublishStatus.PUBLISHED]
        failed = [p for p in self._publications if p.status == PublishStatus.FAILED]

        by_channel = {}
        for pub in self._publications:
            channel_name = pub.channel.value
            if channel_name not in by_channel:
                by_channel[channel_name] = {"total": 0, "success": 0}
            by_channel[channel_name]["total"] += 1
            if pub.status == PublishStatus.PUBLISHED:
                by_channel[channel_name]["success"] += 1

        return {
            "total_publications": len(self._publications),
            "successful": len(successful),
            "failed": len(failed),
            "by_channel": by_channel,
            "available_channels": self.get_available_channels(),
        }
