import sys
from pathlib import Path

# Let tests import the helpers next to them (fakes.py).
sys.path.insert(0, str(Path(__file__).parent))
