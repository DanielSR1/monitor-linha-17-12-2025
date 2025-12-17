# producao/plc_state.py
# Guarda o estado atual do PLC de forma thread-safe.

import threading

_lock = threading.Lock()
_state = None

def set_state(value):
    global _state
    with _lock:
        _state = bool(value)

def get_state():
    with _lock:
        return _state
