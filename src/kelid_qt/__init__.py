"""Native Qt desktop interface for Abinot Kelid.

The desktop application talks to ``KelidService`` directly and never opens the
localhost HTTP server. Widgets, palette, typography and layout follow the
existing web interface in ``src/kelid/web``.
"""

from __future__ import annotations

__version__ = "0.6.0"
__all__ = ["__version__"]
