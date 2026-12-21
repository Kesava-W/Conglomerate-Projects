"""Build the hub site into _site/.

Copies the hub files, then pulls in each story that has a `repo` in stories.json
(private story repos are read with the STORY_REPOS_TOKEN secret). A story whose
`releaseDate` has not arrived yet is left out, so its files are not on the web at all.
"""
import base64, datetime, json, os, re, shutil, stat, subprocess, sys


def _writable(func, path, _exc):
    os.chmod(path, stat.S_IWRITE)   # git's pack files are read-only, which blocks deletion on Windows
    func(path)


def rmtree(path):
    shutil.rmtree(path, onerror=_writable)

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HUB, "_site")
SKIP = {".git", ".github", "scripts", "_site", ".story-cache", "shas.txt", "README.md"}
token = os.environ.get("STORY_REPOS_TOKEN", "")
today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

rmtree(OUT) if os.path.isdir(OUT) else None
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

CACHE = os.path.join(HUB, ".story-cache")   # kept between builds by the workflow


def git(*args, **kw):
    return subprocess.run(["git", "-c", f"http.extraheader={header}", *args], check=True, **kw)


def head_sha(repo):
    r = subprocess.run(["git", "-c", f"http.extraheader={header}", "ls-remote", f"https://github.com/{repo}.git", "HEAD"],
                       capture_output=True, text=True)
    if r.returncode or not r.stdout.split():
        sys.exit(f"could not read {repo}: {r.stderr.strip()}")
    return r.stdout.split()[0]


def released():
    for s in stories:
        if not s.get("repo"):
            continue
        if s.get("releaseDate", "") > today:
            print(f"skip {s['slug']}: not released until {s['releaseDate']}")
            continue
        yield s


if "--shas" in sys.argv:
    # Used to name the cache: it changes only when a story repo has a new commit.
    if not token:
        sys.exit("STORY_REPOS_TOKEN is not set")
    with open(os.path.join(HUB, "shas.txt"), "w") as f:
        for s in released():
            f.write(f"{s['slug']} {head_sha(s['repo'])}\n")
    sys.exit(0)

for s in released():
    repo = s["repo"]
    if not token:
        sys.exit("STORY_REPOS_TOKEN is not set")
    dest = os.path.join(OUT, "stories", s["slug"])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    sha = head_sha(repo)
    cached = os.path.join(CACHE, s["slug"])
    marker = os.path.join(cached, ".sha")
    if os.path.isfile(marker) and open(marker).read().strip() == sha:
        print(f"cache hit {s['slug']}")
    else:
        print(f"cloning {s['slug']}")
        rmtree(cached) if os.path.isdir(cached) else None
        os.makedirs(CACHE, exist_ok=True)
        git("clone", "--depth", "1", "--quiet", f"https://github.com/{repo}.git", cached)
        rmtree(os.path.join(cached, ".git"))
        open(marker, "w").write(sha)
    shutil.copytree(cached, dest)
    os.remove(os.path.join(dest, ".sha"))
    if os.path.isdir(os.path.join(dest, ".github")):
        rmtree(os.path.join(dest, ".github"))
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
