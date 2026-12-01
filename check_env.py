"""Run `python check_env.py` to confirm the environment is ready."""
import importlib
import sys

ok = True
print(f"Python {sys.version.split()[0]}", "OK" if sys.version_info >= (3, 10) else "-> need 3.10+")
for pkg in ["streamlit", "pandas", "numpy", "plotly", "sklearn", "google.genai", "dotenv", "faker", "sqlite3"]:
    try:
        mod = importlib.import_module(pkg)
        print(f"  {pkg:<14} {getattr(mod, '__version__', 'ok')}")
    except ImportError:
        ok = False
        print(f"  {pkg:<14} MISSING")

from utils.helpers import get_secret
key = get_secret("GEMINI_API_KEY")
if not key or key == "your-key-here":
    print("Gemini key: not set (add it to .env)")
else:
    try:
        from modules.ai_assistant import ask, available_models, resolve_model
        print("Gemini models available to your key:", ", ".join(available_models()[:5]), "...")
        print("Using model:", resolve_model())
        print("Gemini test:", ask("Reply with the single word: ready").strip(), f"(answered by {ask.last_model})")
    except Exception as e:
        ok = False
        print("Gemini test failed:", e)

print("\nAll good." if ok else "\nFix the items above, then rerun.")
