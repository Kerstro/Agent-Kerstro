"""Find out why Kerstro says the Google API key looks wrong. Run from the project folder:
    python check_gemini_key.py
Never prints the key itself, only safe facts about it.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMES = ("KERSTRO_GOOGLE_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY")


def describe(label: str, value: str) -> None:
    flags = []
    if value != value.strip():
        flags.append("has leading/trailing spaces")
    if re.search(r"\s", value.strip()):
        flags.append("contains a space or line break inside")
    if "#" in value:
        flags.append("contains '#' (an inline comment was probably read as part of the key)")
    if any(c in value for c in "\"'`“”‘’"):
        flags.append("contains quote characters")
    if value.lower().startswith(("your", "paste", "<", "xxx", "changeme")) or "key" in value.lower()[:8]:
        flags.append("looks like a placeholder")
    print(f"  {label}: length {len(value)}, starts with {value[:4]!r}, ends with {value[-2:]!r}"
          + (f"  <-- {'; '.join(flags)}" if flags else ""))


print("== 1. What is in your .env file (values hidden) ==")
env_path = ROOT / ".env"
file_values = {}
if not env_path.exists():
    print("  No .env file here. Copy .env.example to .env first.")
else:
    for number, raw in enumerate(env_path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip()
        if name in NAMES:
            file_values[name] = value
            describe(f"line {number} {name}", value)
    for name in NAMES:
        if name not in file_values:
            print(f"  {name}: not in .env")

print("\n== 2. What Windows/your terminal already has set (these override .env) ==")
found = False
for name in NAMES:
    value = os.environ.get(name)
    if value is not None:
        found = True
        same = file_values.get(name, "").strip().strip("\"'") == value
        describe(f"{name} (from the environment)", value)
        if file_values and not same:
            print("    ^ this value is DIFFERENT from .env, and the environment value wins")
if not found:
    print("  none set outside .env (good)")

print("\n== 3. Live test of the key Kerstro would use ==")
sys.path.insert(0, str(ROOT))
try:
    from runtime import load_env

    load_env(ROOT / ".env")
except Exception as exc:
    print(f"  (could not use Kerstro's .env loader: {exc})")
key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY") or ""
if not key:
    print("  No key found at all.")
else:
    describe("key in use", key)
    try:
        from google import genai

        client = genai.Client(api_key=key)
        names = [m.name for m in client.models.list()]
        print(f"  Google accepted the key. {len(names)} models available, for example:")
        for n in names[:5]:
            print(f"    {n}")
    except Exception as exc:
        print(f"  Google rejected it: {type(exc).__name__}: {str(exc)[:200]}")

print("\nIf Google accepted the key but Kerstro still complains, the format check in Kerstro's")
print("code is too strict: send me that part of providers.py. If Google rejected it, make a")
print("new key at aistudio.google.com/apikey and put it on ONE line in .env with no quotes.")
