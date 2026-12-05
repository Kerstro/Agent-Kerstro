"""Build a small, safe zip of your Kerstro project for review.

Put this file in the project root and run:
    python make_review_bundle.py
Options:
    --since TAG     only include files changed since this git tag/commit (small follow-up bundles)
    --run-tests     run pytest and include the result summary
    --max-mb 25     split into several zips when the total is bigger than this

What it does:
  - leaves out .venv, browser profile, caches, logs, models, downloads, tokens, .env, memory
  - skips any file over 1 MB (listed in the manifest)
  - REDACTS anything that looks like an API key in the copies it makes (your files are not changed)
  - writes BUNDLE_MANIFEST.md: file list, sizes, line counts, git history, installed packages
"""
import argparse, fnmatch, os, re, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {".venv", "venv", "env", "__pycache__", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache",
             "node_modules", "browser_profile", "workspace", "downloads", "screenshots", "logs", "models",
             "dist", "build", ".idea", ".vscode", "playwright-browsers", "app_playbooks_cache", ".kerstro-cache"}
SKIP_FILES = [".env", "*.env", ".env.*", "*token*.json", "client_secret*", "*oauth_client*.json", "gmail_oauth*",
              "memory.txt", "*.jsonl", ".kerstro-*.json", ".trillion-*.json", "*.log", "*.sqlite*", "*.db",
              "*.onnx", "*.gguf", "*.bin", "*.pt", "*.safetensors", "*.pyc", "*.zip", "*.rar", "*.7z",
              "*.png", "*.jpg", "*.jpeg", "*.gif", "*.mp3", "*.wav", "*.mp4", "*.exe", "*.dll", "*.pdf"]
KEEP_EXAMPLES = {".env.example", ".env.sample"}
TEXT_EXT = {".py", ".md", ".txt", ".toml", ".json", ".yaml", ".yml", ".cfg", ".ini", ".bat", ".ps1", ".html",
            ".css", ".js", ".ts", ".example", ".sh", ".csv"}
SECRETS = [re.compile(p) for p in (
    r"AIza[0-9A-Za-z_\-]{20,}", r"AQ\.[0-9A-Za-z._\-]{20,}", r"\bsk[-_][0-9A-Za-z_\-]{20,}",
    r"\bghp_[0-9A-Za-z]{30,}", r"\bxox[bap]-[0-9A-Za-z\-]{10,}",
    r"(?i)(api[_-]?key|secret|token|password|passwd)(\s*[=:]\s*)['\"]([^'\"\s]{12,})['\"]")]
MAX_FILE = 1_000_000

def skipped(rel: Path) -> bool:
    if any(part in SKIP_DIRS for part in rel.parts[:-1]):
        return True
    name = rel.name
    if name in KEEP_EXAMPLES:
        return False
    return any(fnmatch.fnmatch(name.lower(), pat.lower()) for pat in SKIP_FILES)

def redact(text: str):
    count = 0
    def sub_generic(m):
        nonlocal count; count += 1
        return f'{m.group(1)}{m.group(2)}"[REDACTED]"'
    def sub_plain(m):
        nonlocal count; count += 1
        return "[REDACTED]"
    text = SECRETS[-1].sub(sub_generic, text)
    for pat in SECRETS[:-1]:
        text = pat.sub(sub_plain, text)
    return text, count

def git(*args):
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since"); ap.add_argument("--run-tests", action="store_true")
    ap.add_argument("--max-mb", type=float, default=25)
    a = ap.parse_args()

    changed = None
    if a.since:
        out = git("diff", "--name-only", a.since) + "\n" + git("ls-files", "--others", "--exclude-standard")
        changed = {l.strip().replace("\\", "/") for l in out.splitlines() if l.strip()}
        if not changed:
            print("git reported no changed files (is the tag right?). Continuing with all files.")
            changed = None

    files, too_big, excluded_count, redactions = [], [], 0, []
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            p = Path(dp) / fn; rel = p.relative_to(ROOT)
            if rel.name == Path(__file__).name or skipped(rel):
                excluded_count += 1; continue
            if changed is not None and rel.as_posix() not in changed:
                continue
            size = p.stat().st_size
            if size > MAX_FILE:
                too_big.append((rel.as_posix(), size)); continue
            files.append((rel, size))
    files.sort()

    payload = []  # (arcname, bytes, lines)
    for rel, size in files:
        data = (ROOT / rel).read_bytes(); lines = 0
        if rel.suffix.lower() in TEXT_EXT or rel.name in KEEP_EXAMPLES:
            try:
                text = data.decode("utf-8"); text, n = redact(text)
                if n: redactions.append((rel.as_posix(), n))
                data = text.encode("utf-8"); lines = text.count("\n") + 1
            except UnicodeDecodeError:
                pass
        payload.append((rel.as_posix(), data, lines))

    m = ["# Bundle manifest", "", f"- Project folder: `{ROOT.name}`", f"- Python: {sys.version.split()[0]}",
         f"- Files included: {len(payload)}  |  excluded by rule: {excluded_count}",
         f"- Total included size: {sum(len(d) for _, d, _ in payload)/1024:.0f} KB",
         f"- Lines of text in included files: {sum(l for *_, l in payload)}"]
    if changed is not None: m.append(f"- Only files changed since `{a.since}`")
    if redactions:
        m += ["", "## Possible secrets redacted in this bundle (your originals are unchanged)"]
        m += [f"- `{f}`: {n} match(es). Consider moving these into `.env`." for f, n in redactions]
    if too_big:
        m += ["", "## Skipped: larger than 1 MB"] + [f"- `{f}` ({s/1e6:.1f} MB)" for f, s in too_big]
    log = git("log", "--oneline", "-15")
    if log: m += ["", "## Recent commits", "```", log, "```"]
    status = git("status", "--short")
    if status: m += ["", "## Uncommitted changes", "```", "\n".join(status.splitlines()[:40]), "```"]
    freeze = ""
    try:
        freeze = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=60).stdout
    except Exception: pass
    if freeze: m += ["", "## Installed packages", "```", freeze.strip(), "```"]
    if a.run_tests:
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header"], cwd=ROOT, capture_output=True, text=True, timeout=900)
            m += ["", "## Test result (tail)", "```", "\n".join((r.stdout + r.stderr).strip().splitlines()[-30:]), "```"]
        except Exception as e:
            m += ["", f"## Tests could not run: {e}"]
    m += ["", "## Files", "", "| file | KB | lines |", "|---|---:|---:|"]
    m += [f"| `{n}` | {len(d)/1024:.1f} | {l} |" for n, d, l in payload]
    manifest = "\n".join(m).encode("utf-8")

    limit = int(a.max_mb * 1024 * 1024)
    groups, cur, cur_size = [], [], 0
    for item in payload:
        if cur and cur_size + len(item[1]) > limit:
            groups.append(cur); cur, cur_size = [], 0
        cur.append(item); cur_size += len(item[1])
    groups.append(cur)
    outs = []
    for i, g in enumerate(groups, 1):
        name = ROOT / (f"kerstro_review_bundle_part{i}.zip" if len(groups) > 1 else "kerstro_review_bundle.zip")
        with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as z:
            if i == 1: z.writestr("BUNDLE_MANIFEST.md", manifest)
            for arc, data, _ in g: z.writestr(arc, data)
        outs.append(name)
    print(f"\nIncluded {len(payload)} files, excluded {excluded_count}, skipped {len(too_big)} over 1 MB.")
    if redactions: print(f"Redacted possible secrets in {len(redactions)} file(s): see BUNDLE_MANIFEST.md inside the zip.")
    for o in outs: print(f"Created {o.name}  ({o.stat().st_size/1024:.0f} KB)")
    print("Upload the zip(s) to the chat. Check that no private data you care about is inside before sending.")

if __name__ == "__main__":
    main()
