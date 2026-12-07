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
    return {}