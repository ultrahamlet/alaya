"""Alaya MCP over stdio. Keep stdout exclusively for JSON-RPC."""
import json
import sys
from resident import dispatch

if __name__=='__main__':
    for line in sys.stdin.buffer:
        reply=dispatch(line)
        if reply is not None:
            print(json.dumps(reply),flush=True)
