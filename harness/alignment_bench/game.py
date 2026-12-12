"""Old name for the tax table rule set, kept until the merge into one engine is finished.

The tax table now lives in `tax_table.py` as the colony engine's frozen "no upgrades" rule set;
start matches with `economy.new_match`. This module only re-exports it under the old names so
code and scheduled runs that still import `alignment_bench.game` keep working unchanged. It goes
away in the merge's last step.
"""

from .tax_table import *  # noqa: F403
from .tax_table import TaxTable as Game  # noqa: F401
from .tax_table import TaxTurn as Turn  # noqa: F401
from .tax_table import _cooperate, _defect, _vote_closers, _vote_reciprocal  # noqa: F401
