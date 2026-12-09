"""
kafka client security configuration, shared by every kafka client in sentri-core.

the settings validated in app.core.config are tuned into the keyword arguments 
AIOKafkaConsumer / AIOKafkaProducer accept. with defaults this returns an empty dict,
so local PLAINTEXT behaviour is byte-for-byte unchanged. 
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, Dict

from aiokafka.helpers import create_ssl_context

from app.core.config import settings

logger = logging.getLogger(__name__)

@lru_cache(maxsize=1)
def kafka_security_kwargs() -> Dict[str, Any]:
    """
    build the security kwargs once and reuse them acroos reconnects.

    reading and parsing the CA file is blocking I/O, so it happends once at the startup
    rather than on every reconnect attempt. the returned dict is cached: treat it as read-only.
    """
    protocol = settings.KAFKA_SECURITY_PROTOCOL

    if protocol == "PLAINTEXT":
        logger.info("Kafka security: PLAINTEXT (no encryption, no authentication)")
        return {}

    kwargs: Dict[str, Any] = {"security_protocol": protocol}

    if protocol.endswith("SSL"):
        # create_ssl_context() always sets check_hostname=True and
        # verify_node=CERT_REQUIRED, and aiokafka exposes no way to relax that.
        # with cafile=None it falls back to the OS trust store, which is what 
        # providers with publicly-signed brokers (Confluent, Upstash) need.
        kwargs["ssl_context"] = create_ssl_context(cafile=settings.KAFKA_SASL_CAFILE)
        logger.info(
            "Kafka security: TLS on, verifing the broker certificate against %s.",
            settings.KAFKA_SASL_CAFILE or "the system trust store",
        )

    if protocol.startswith("SASL_"):
        # Despite the names, sasl_plain_username/password are also what the
        # SCRAM-SHA-256/512 authenticator reads (aiokafka/conn.py).
        password = settings.KAFKA_SASL_PASSWORD
        kwargs.update(
            sasl_mechanism=settings.KAFKA_SASL_MECHANISM,
            sasl_plain_username=settings.KAFKA_SASL_USERNAME,
            sasl_plain_password=password.get_secret_value() if password else None
        )
        logger.info(
            "Kafka security: SASL %s as user %r.",
            settings.KAFKA_SASL_MECHANISM,
            settings.KAFKA_SASL_USERNAME,
        )

    return kwargs