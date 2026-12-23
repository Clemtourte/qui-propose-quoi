"""Read a source page as text lines, for checking quotes, dates and functions before they are written.

Usage: python lire.py <dossier de cache> <url> [mot ...]
With words: prints only the lines containing one of them, with one line of context. The page is fetched once, then
served from the cache directory. Only official pages belong in donnees/soutiens/pages; press pages stay out of the repo.
"""

import html
import re
import subprocess
import sys
from datetime import date
from hashlib import sha1
from pathlib import Path


def lignes(url: str, cache: Path) -> list[str]:
    nom = re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"^https?://(www\.)?", "", url)).strip("_")
    f = cache / f"{nom[:80]}_{sha1(url.encode()).hexdigest()[:8]}.txt"
    if f.exists():
        return f.read_text(encoding="utf-8").split("\n")
    agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"
    brut = subprocess.run(
        ["curl", "-s", "-L", "-m", "25", "--compressed", "--ssl-revoke-best-effort", "-A", agent, url],
        check=False,
        capture_output=True,
    ).stdout
    t = brut.decode("utf-8", errors="replace")
    metas = re.findall(
        r'(?:article:published_time|datePublished|article:modified_time)"?\s*(?:content=|:)\s*"([^"]+)"', t
    )
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", "", t, flags=re.DOTALL)
    t = re.sub(r"</?(?:a|b|strong|em|i|span|sup)\b[^>]*>", "", t)
    out = [re.sub(r"\s+", " ", x).strip() for x in html.unescape(re.sub(r"<[^>]+>", "\n", t)).split("\n")]
    out = [f"# {url}", f"# lu le {date.today().isoformat()}", f"# dates : {sorted(set(metas))}"] + [x for x in out if x]
    if len(out) > 15:
        f.write_text("\n".join(out), encoding="utf-8")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    page = lignes(sys.argv[2], Path(sys.argv[1]))
    mots = [m.lower() for m in sys.argv[3:]]
    garde = {j for i, x in enumerate(page) if any(m in x.lower() for m in mots) for j in (i - 1, i, i + 1)}
    print("\n".join(page if not mots else page[:3] + [page[i] for i in sorted(garde) if 3 <= i < len(page)]))
