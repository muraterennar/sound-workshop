"""MCP sunucusunu herhangi bir klasörden başlatmak için giriş noktası."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ses_atolyesi.mcp_server import main  # noqa: E402

main()
