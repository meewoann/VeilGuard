import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fixtures"))
import make_fixtures  # noqa: E402

make_fixtures.build()  # fixtures are generated, not committed
