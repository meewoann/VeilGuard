import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND / "fixtures"))
sys.path.insert(0, str(BACKEND / "scripts"))
import make_fixtures  # noqa: E402

make_fixtures.build()  # fixtures are generated, not committed
