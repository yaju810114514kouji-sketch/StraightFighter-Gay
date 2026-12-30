# StraightFighter auto-update launcher
# 起動前にGitHubの最新版をチェックして、更新があれば自動でダウンロードします。
# 素材(characters/stages/fonts)は上書きしません。コード等だけ更新します。
import io, json, os, shutil, subprocess, sys, urllib.request, zipfile

REPO = "yaju810114514kouji-sketch/StraightFighter-Gay"
BRANCH = "main"
HERE = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(HERE, ".version")

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "StraightFighter-Launcher"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()

def update():
    try:
        data = json.loads(fetch(f"https://api.github.com/repos/{REPO}/commits/{BRANCH}"))
        latest = data["sha"]
    except Exception as e:
        print("アップデート確認失敗（オフライン？）そのまま起動します:", e)
        return
    current = ""
    if os.path.exists(VERSION_FILE):
        current = open(VERSION_FILE).read().strip()
    if current == latest:
        print("最新版です")
        return
    print("新しいバージョンがあります。ダウンロード中...")
    try:
        blob = fetch(f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}")
        z = zipfile.ZipFile(io.BytesIO(blob))
        for name in z.namelist():
            parts = name.split("/", 1)
            if len(parts) < 2 or not parts[1] or name.endswith("/"):
                continue
            rel = parts[1]
            dest = os.path.join(HERE, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(name) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
        open(VERSION_FILE, "w").write(latest)
        print("アップデート完了！")
    except Exception as e:
        print("アップデート失敗。そのまま起動します:", e)

if __name__ == "__main__":
    os.chdir(HERE)
    update()
    subprocess.run([sys.executable, os.path.join(HERE, "game_common_complete.py")])
