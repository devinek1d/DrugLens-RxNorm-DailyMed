import re
import sys
match = re.search(r"\b(demo[ab])\b", sys.stdin.read(), re.I)
print("Demo" + match[1][-1].upper() if match else "")
