import re
import sys

def identify_product(text):
    """Match catalog names and common Russian spellings."""
    aliases = {
        "Claritin": r"claritin|кларитин[аеу]?",
        "Zyrtec": r"zyrtec|зиртек[аеу]?",
    }
    matches = [key for key, pattern in aliases.items()
               if re.search(rf"\b(?:{pattern})\b", text, re.I)]
    return matches[0] if len(matches) == 1 else None

if __name__ == "__main__":
    print(identify_product(sys.stdin.read()) or "")
