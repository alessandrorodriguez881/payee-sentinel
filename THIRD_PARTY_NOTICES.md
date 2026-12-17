# Third-party notices

The repository is under the MIT License (`LICENSE`), except as follows.

- **Code.** The MCP part of `payee_sentinel/context/meko.py` follows the reference client in
  [yugabyte/canned-agents](https://github.com/yugabyte/canned-agents)
  (`adlc-review-agent/src/adlc_review_agent/meko_client.py`), licensed under the Apache License 2.0, whose text is in
  `LICENSES/Apache-2.0.txt`. It was written anew for this project, following that client's approach: initialize once,
  keep the `Mcp-Session-Id`, read SSE or JSON replies, unwrap double-encoded JSON.
- **Data.** Round 9's supplier payments (Ayuntamiento de Madrid) and round 10's login dataset (RBA) are under
  Creative Commons Attribution 4.0; their sources, citations and what was kept are in `data/README.md`.
