from __future__ import annotations

import json

from harness_core.logger import get_logger
from harness_core.stores.base import AuditEventBusBase

logger = get_logger(__name__)

_EXCHANGE = "harness.audit"


class NullAuditEventBus(AuditEventBusBase):
    async def publish(self, event: dict) -> None:
        pass

    async def ready(self) -> bool:
        return True


class RabbitMQAuditEventBus(AuditEventBusBase):
    def __init__(self, rabbitmq_url: str) -> None:
        self._url = rabbitmq_url
        self._connection = None
        self._channel = None
        self._exchange = None

    async def _get_exchange(self):
        if self._connection is None or self._connection.is_closed:
            import aio_pika
            self._connection = await aio_pika.connect_robust(self._url)
            self._channel = await self._connection.channel()
            self._exchange = await self._channel.declare_exchange(
                _EXCHANGE, aio_pika.ExchangeType.FANOUT, durable=True,
            )
        return self._exchange

    async def publish(self, event: dict) -> None:
        import aio_pika
        exchange = await self._get_exchange()
        body = json.dumps(event, default=str).encode()
        await exchange.publish(
            aio_pika.Message(body=body, content_type="application/json"),
            routing_key="",
        )
        logger.info("audit_event_published", event_type=event.get("event_type"))

    async def ready(self) -> bool:
        try:
            await self._get_exchange()
            return True
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        if self._connection and not self._connection.is_closed:
            await self._connection.close()
