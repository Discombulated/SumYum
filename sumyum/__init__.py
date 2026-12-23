"""SumYum reservation agent — Sarvam FDSE assignment.

Modules:
  db          SQLite schema, deterministic 60-location seed, queries
  tools       JSON-Schema tool definitions + validated dispatch
  llm         OpenAI-compatible client (live) + FakeLLM (tests)
  mock_llm    deterministic offline fallback, clearly labelled, not an LLM
  agent       LLM tool-calling loop with user-confirmation gate
  mcp_server  MCP-compatible (tools subset) JSON-RPC stdio server
"""
