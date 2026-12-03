"""harmony_agent - eyes (HDC), hands (ESP32-S3 HID), and a disciplined protocol.

Public surface:

    from harmony_agent import Config, Device, load
    cfg = load()
    dev = Device(cfg)
    obs = dev.observe()
    dev.action(obs.oid, {"type": "tap", "element": 12})
"""

from .config import Config, load  # noqa: F401
from .device import ActionError, Device, Observation  # noqa: F401
from .hdc import Hdc, HdcError, jpeg_size  # noqa: F401
from .uitree import Element, UiTree, norm_to_px, px_to_norm  # noqa: F401

__all__ = [
    "Config", "load", "Device", "Observation", "ActionError",
    "Hdc", "HdcError", "jpeg_size", "Element", "UiTree", "norm_to_px", "px_to_norm",
]
__version__ = "0.2.0"
