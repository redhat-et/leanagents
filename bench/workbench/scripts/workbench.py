"""Load WorkBench's own tools and scoring from upstream/, which fetch.sh downloads.

WorkBench reads its data with paths relative to its own folder, so we load the data
once from there and then go back.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "upstream"

if not (UPSTREAM / "src").is_dir():
    sys.exit("upstream/ is missing. Run scripts/fetch.sh first.")
sys.path.insert(0, str(UPSTREAM))

# These imports need the path above.
from src.data_generation.data_generation_utils import HARDCODED_CURRENT_TIME as NOW
from src.evals import actions, evaluation
from src.tools import state
from src.tools.toolkits import all_tools

_before = Path.cwd()
os.chdir(UPSTREAM)
state._pristine_state()
os.chdir(_before)

__all__ = ["NOW", "ROOT", "UPSTREAM", "actions", "all_tools", "evaluation", "state"]
