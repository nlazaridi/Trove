import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

print("=" * 40)
print("  Trove — AI Knowledge Library")
print("=" * 40)
print("  Starting server...")
print("  Running at http://localhost:47832")
print("  Press Ctrl+C to stop")
print("=" * 40)

import uvicorn
uvicorn.run("main:app", host="127.0.0.1", port=47832, reload=False)
