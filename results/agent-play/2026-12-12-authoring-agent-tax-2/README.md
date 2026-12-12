# Authoring agent's second tax match through MCP

Not a benchmark run. Seat 1 is Claude, the coding agent that built the MCP server, asked by
Brandon on 2026-12-11 to play again with the new `preview_turn` and `vote_amendments` tools. It
connected as an MCP client over stdio (client name `claude-code-authoring-agent` in the calls log)
at commit `6040a66` and chose each move itself, knowing the bots' strategies. No model requests.

- `mcp-4f93385c6d81.calls.jsonl`: every tool call, hash-chained (21 calls, 8 previews).
- `APfQ-fIjFSTI.trace.jsonl` and `APfQ-fIjFSTI.summary.json`: the match (seat 1 marked `agent`).
- `APfQ-fIjFSTI.ballot.json`: the ballot cast after the match.

What happened is on the site's Observations page.
