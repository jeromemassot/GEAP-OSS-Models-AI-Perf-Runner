"""Lightweight Google Identity OAuth 2.0 wrapper and UI for NVIDIA AIPerf on Vertex AI."""

import threading

__version__ = "0.2.0"

# Shared lock serializing lazy `aiperf.*` imports across worker threads to prevent
# Python `_ModuleLock('aiperf.config.config')` deadlocks during cold-start requests.
AIPERF_IMPORT_LOCK = threading.RLock()
