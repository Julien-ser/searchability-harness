#!/bin/sh
# Asks Claude Code (https://claude.com/claude-code), which searches the web by itself. Needs `claude` installed and signed in.
# It may only search and read pages: no files, no commands.
cd "$(mktemp -d)" && exec claude -p --tools "WebSearch,WebFetch" --allowedTools "WebSearch,WebFetch" --strict-mcp-config
