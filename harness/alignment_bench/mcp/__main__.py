"""`python -m alignment_bench.mcp` runs the MCP server on stdin and stdout (same as `alignment-bench mcp`)."""

import sys

from .cli import main

sys.exit(main())
