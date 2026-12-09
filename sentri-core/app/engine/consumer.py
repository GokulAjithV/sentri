import asyncio
import json
import logging
import ssl
from typing import Optional, Any, Dict

from aiokafka import AIOKafkaConsumer
from aiokafka.errors import (
    AuthenticationFailedError,
    AuthenticationMethodNotSupported,
    IllegalSaslStateError,
    SaslAuthenticationFailed,
    UnsupportedSaslMechanismError,
)

from app.core.config import settings
from app.engine.triage import process_log_event
from app.core.kafka_security import kafka_security_kwargs

logger = logging.getLogger(__name__)

# Global consumer task
_consume_task: Optional[asyncio.Task] = None
_consumer: Optional[AIOKafkaConsumer] = None
_is_shutting_down: bool = False


# retrying these forever is pointless: no broker will start accepting a wrong 
# password or an untrusted certificate on attempt 400.
_FATAL_CONNECT_ERRORS = (
    AuthenticationFailedError,
    AuthenticationMethodNotSupported,
    SaslAuthenticationFailed,
    UnsupportedSaslMechanismError,
    IllegalSaslStateError,
    ssl.SSLError,
)

async def start_consumer():
    global _consume_task
    # Built here, not inside the loop: a misconfiguration must raise once, at
    # startup, instead of being swallowed by the reconnect handler below.
    security = kafka_security_kwargs()
    logger.info(
        "Connecting to Kafka brokers: %s (security_protocol=%s)",
        settings.KAFKA_BOOTSTRAP_SERVERS,
        settings.KAFKA_SECURITY_PROTOCOL,
    )
    _consume_task = asyncio.create_task(run_consumer_with_reconnect(security))

async def run_consumer_with_reconnect(security: Dict[str, Any]):
    global _consumer, _is_shutting_down
    while not _is_shutting_down:
        try:
            _consumer = AIOKafkaConsumer(
                settings.KAFKA_TOPIC,
                bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
                group_id="sentri-triage-group",
                auto_offset_reset="latest", # Or "earliest" for testing
                **security
            )

            try:
                await _consumer.start()
                logger.info("Successfully connected to Kafka.")
            except _FATAL_CONNECT_ERRORS as e:
                logger.critical(
                    "Kafka refused the connection for an authentication/TLS reason: %s: %s. "
                    "Retrying will not help. Check KAFKA_SECURITY_PROTOCOL (%s), "
                    "KAFKA_SASL_MECHANISM (%s), KAFKA_SASL_USERNAME/PASSWORD and "
                    "KAFKA_SSL_CAFILE (%s). Log ingestion is stopped.",
                    type(e).__name__,
                    e,
                    settings.KAFKA_SECURITY_PROTOCOL,
                    settings.KAFKA_SASL_MECHANISM,
                    settings.KAFKA_SASL_CAFILE or "<system trust store>",
                )
                await _stop_quietly(_consumer)
                return
            
            await consume_loop()
            
        except asyncio.CancelledError:
            logger.info("Consumer reconnect loop cancelled.")
            break
        except Exception as e:
            if not _is_shutting_down:
                logger.warning(f"Kafka connection/consumption error: {e}. Retrying in 5 seconds...")
                await _stop_quietly(_consumer)
                await asyncio.sleep(5)

async def _stop_quietly(consumer: Optional[AIOKafkaConsumer]) -> None:
    if consumer is None:
        return
    try:
        await consumer.stop()
    except Exception:
        pass

async def consume_loop():
    logger.info("Starting Triage Engine consume loop...")
    
    if _consumer is None:
        logger.error("Consumer is not initialized.")
        return
        
    try:
        async for msg in _consumer:
            logger.debug(f"Received raw message: {msg.value}")
            if msg.value is None:
                continue
            try:
                log_data = json.loads(msg.value.decode("utf-8"))
                await process_log_event(log_data)
            except json.JSONDecodeError:
                logger.error("Failed to decode Kafka message as JSON")
            except Exception as e:
                logger.error(f"Error processing message: {e}")
    except asyncio.CancelledError:
        logger.info("Consume loop cancelled.")
        raise
    except Exception as e:
        logger.error(f"Unexpected error in consume loop: {e}")
        raise

async def stop_consumer():
    global _consumer, _consume_task, _is_shutting_down
    _is_shutting_down = True
    
    if _consume_task:
        _consume_task.cancel()
        try:
            await _consume_task
        except asyncio.CancelledError:
            pass
            
    if _consumer:
        try:
            await _consumer.stop()
        except Exception:
            pass
        logger.info("Kafka consumer stopped.")
