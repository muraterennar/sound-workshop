"""Entry point that starts the MCP server from any working directory."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sound_workshop.mcp_server import main  # noqa: E402

main()
