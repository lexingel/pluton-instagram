"""Claude sabah görevi: o günün PNG'lerini JPEG'e çevirir, manifest ile birlikte GitHub'a (git push) yükler.

Kullanım: python3 push_day.py <YYYY-MM-DD> <posts.json>
posts.json: [{"png": "/yol/x.png", "file": "1-sabah.jpg", "caption": "...", "time": "08:00"}, ...]
  carousel: {"pngs": [...], "files": ["a.jpg", ...], "caption": "...", "time": "15:30", "type": "carousel"}
Ortam (isteğe bağlı): GH_PAT, GH_REPO (varsayılan lexingel/pluton-instagram)
Not: Claude ortamında GitHub REST API kapalı; git üzerinden yüklenir.
"""
import json, os, subprocess, sys, tempfile
from PIL import Image

def convert_and_manifest(day, spec, folder):
    """JPEG'e çevirir; kök dizinde düz dizi manifest yazar. Carousel satırları tek nesne üretir."""
    os.makedirs(folder, exist_ok=True)
    manifest = []
    for p in spec:
        if p.get("type") == "carousel":
            names = list(p["files"])
            sources = list(p.get("pngs") or [])
            if len(sources) != len(names):
                raise SystemExit("carousel: pngs ve files aynı uzunlukta olmalı")
            for src, name in zip(sources, names):
                Image.open(src).convert("RGB").save(
                    os.path.join(folder, name), "JPEG", quality=92, optimize=True)
            manifest.append({
                "type": "carousel",
                "files": names,
                "file": names[0],
                "caption": p["caption"],
                "publish_at": f"{day}T{p['time']}:00+03:00",
                "status": "pending",
            })
        else:
            Image.open(p["png"]).convert("RGB").save(
                os.path.join(folder, p["file"]), "JPEG", quality=92, optimize=True)
            manifest.append({"file": p["file"], "caption": p["caption"],
                             "publish_at": f"{day}T{p['time']}:00+03:00", "status": "pending"})
    json.dump(manifest, open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    return manifest


if __name__ == "__main__":
    day, spec = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
    repo = os.environ.get("GH_REPO", "lexingel/pluton-instagram")
    tok = os.environ.get("GH_PAT", "")
    # Claude rutininde depo "kaynak" olarak ekliyse kimlik bilgisini git proxy'si ekler; anahtar gerekmez.
    url = f"https://x-access-token:{tok}@github.com/{repo}.git" if tok else f"https://github.com/{repo}.git"
    work = tempfile.mkdtemp()

    def git(*a):
        r = subprocess.run(["git", "-C", work, *a], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit((r.stdout + r.stderr).replace(tok, "***") if tok else (r.stdout + r.stderr))
        return r.stdout

    subprocess.run(["git", "clone", "-q", "--depth", "1", url, work], check=True, capture_output=True)
    git("config", "user.name", "Claude"); git("config", "user.email", "noreply@anthropic.com")
    folder = os.path.join(work, "posts", day)
    manifest = convert_and_manifest(day, spec, folder)
    git("add", "posts")
    git("commit", "-q", "-m", f"{day} postları")
    for i in range(3):  # yayıncı aynı anda durum yazmışsa yeniden dene
        try:
            git("push", "-q", "origin", "HEAD:main"); break
        except SystemExit as e:
            if i == 2 or "403" in str(e) or "denied" in str(e):
                raise
            git("pull", "-q", "--rebase", "origin", "main")
    print("yüklendi:", f"posts/{day}", [m["file"] for m in manifest])
