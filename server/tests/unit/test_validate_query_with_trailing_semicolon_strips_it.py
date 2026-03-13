import sys
import pathlib
from unittest.mock import MagicMock, AsyncMock

server_dir = pathlib.Path(__file__).resolve().parents[2]
if str(server_dir) not in sys.path:
    sys.path.insert(0, str(server_dir))