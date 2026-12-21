"""Build the hub site into _site/.

Copies the hub files, then pulls in each story that has a `repo` in stories.json
(private story repos are read with the STORY_REPOS_TOKEN secret). A story whose
`releaseDate` has not arrived yet is left out, so its files are not on the web at all.
"""
import base64, datetime, json, os, re, shutil, subprocess, sys

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HUB, "_site")
SKIP = {".git", ".github", "scripts", "_site", "README.md"}
token = os.environ.get("STORY_REPOS_TOKEN", "")
today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT)
for name in os.listdir(HUB):
    if name in SKIP:
        continue
    src = os.path.join(HUB, name)
    if os.path.isdir(src):
        shutil.copytree(src, os.path.join(OUT, name))
    else:
        shutil.copy2(src, OUT)

stories = json.load(open(os.path.join(HUB, "stories.json"), encoding="utf8"))["stories"]
header = "AUTHORIZATION: basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()
tag = re.compile(r'<script\s+src="/Conglomerate-Projects/stats\.js"\s*>')

for s in stories:
    repo = s.get("repo")
    if not repo:
        continue
    if s.get("releaseDate", "") > today:
        print(f"skip {s['slug']}: not released until {s['releaseDate']}")
        continue
    if not token:
        sys.exit("STORY_REPOS_TOKEN is not set")
    dest = os.path.join(OUT, "stories", s["slug"])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    subprocess.run(["git", "-c", f"http.extraheader={header}", "clone", "--depth", "1", "--quiet",
                    f"https://github.com/{repo}.git", dest], check=True)
    shutil.rmtree(os.path.join(dest, ".git"), ignore_errors=True)
    shutil.rmtree(os.path.join(dest, ".github"), ignore_errors=True)
    # The counter names a story from the first part of its address, which is now the hub's.
    # Keep the old name so the existing counts carry over.
    stats_id = s.get("statsId") or repo.split("/")[1]
    for root, _, files in os.walk(dest):
        for f in files:
            if f.lower().endswith((".html", ".htm")):
                p = os.path.join(root, f)
                t = open(p, encoding="utf8").read()
                t2 = tag.sub(f'<script data-story-id="{stats_id}" src="/Conglomerate-Projects/stats.js">', t)
                if t2 != t:
                    open(p, "w", encoding="utf8", newline="").write(t2)
    print(f"added {s['slug']} from {repo}")
