"""발급받은 키·토큰을 붙여넣으면 장기 토큰으로 바꾸고 GitHub Secrets에 바로 등록한다.

  python setup_secrets.py

- 입력값은 화면에 보이지 않고, 파일에도 저장하지 않습니다.
- 아무것도 입력하지 않고 Enter를 누르면 그 항목은 건너뜁니다(나중에 다시 실행해서 채워도 됨).
- 필요: gh 로그인(gh auth login), pip install requests
"""
import getpass
import json
import subprocess
import sys
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com/v23.0"
META_APP_ID = "1704096311103715"  # Steady365 Auto Post
THREADS = "https://graph.threads.net"


def dedupe(v: str) -> str:
    """터미널에서 같은 값이 여러 번 붙여넣어진 경우(abcabcabc) 한 번만 남긴다."""
    v = "".join(v.split())
    for n in range(2, 6):
        if len(v) % n == 0 and v == v[: len(v) // n] * n:
            return v[: len(v) // n]
    return v


def ask(label: str) -> str:
    v = dedupe(getpass.getpass(f"{label} (붙여넣고 Enter, 건너뛰려면 그냥 Enter): "))
    if v:
        print(f"  (받은 길이: {len(v)}자)")
    return v


def saved(name: str) -> bool:
    return PENDING.exists() and name in json.loads(PENDING.read_text(encoding="utf-8"))


def get(url: str, **params) -> dict:
    r = requests.get(url, params=params, timeout=30)
    data = r.json()
    if r.status_code >= 400 or "error" in data:
        msg = data.get("error", {}).get("message", data) if isinstance(data, dict) else data
        sys.exit(f"\n❌ API 오류: {msg}")
    return data


PENDING = Path(__file__).parent / ".pending_secrets.json"  # gh 로그인이 안 된 창에서 실행할 때 임시 보관 (.gitignore)
GH_OK = None


def repo_name() -> str:
    global GH_OK
    repo = "steady365/steady365-sns-bot"
    out = subprocess.run(["gh", "secret", "list", "--repo", repo], capture_output=True, text=True)
    GH_OK = out.returncode == 0
    if not GH_OK:
        print("(이 창에서는 GitHub 로그인이 안 돼 있어서, 값을 임시 파일에 두고 나중에 한 번에 등록합니다.)")
    return repo


def gh_set(repo: str, name: str, value: str) -> bool:
    r = subprocess.run(["gh", "secret", "set", name, "--repo", repo], input=value, text=True, capture_output=True)
    if r.returncode != 0:
        print(f"  ❌ {name} 등록 실패: {r.stderr.strip()}")
    return r.returncode == 0


def set_secret(repo: str, name: str, value: str):
    if GH_OK:
        if gh_set(repo, name, value):
            print(f"  ✅ {name} 등록 완료")
        return
    data = json.loads(PENDING.read_text(encoding="utf-8")) if PENDING.exists() else {}
    data[name] = value
    PENDING.write_text(json.dumps(data), encoding="utf-8")
    print(f"  ✅ {name} 받음")


def upload_pending():
    """임시 파일의 값을 GitHub Secrets에 등록하고 파일을 지운다 (gh 로그인된 곳에서 실행)."""
    repo = "steady365/steady365-sns-bot"
    data = json.loads(PENDING.read_text(encoding="utf-8"))
    ok = all([gh_set(repo, k, v) for k, v in data.items()])
    PENDING.unlink()
    print("등록:", ", ".join(data), "" if ok else "(일부 실패)")


def main(only_ig: bool = False):
    repo = repo_name()
    print(f"\n저장소: {repo}\n")
    if only_ig:  # 인스타 토큰만 새로 받기 (권한 추가 후)
        PENDING.unlink(missing_ok=True)
        setup_instagram(repo)
        print("\n완료! 이 창은 닫아도 돼요. Claude에게 '완료'라고 알려 주세요.")
        return

    print("[1/4] Claude API 키 (console.anthropic.com에서 만든 sk-ant-... 키)")
    if saved("ANTHROPIC_API_KEY"):
        print("  ✅ 이미 받음 — 건너뜀")
    elif key := ask("ANTHROPIC_API_KEY"):
        set_secret(repo, "ANTHROPIC_API_KEY", key)

    setup_instagram(repo)
    setup_rest(repo)


def setup_instagram(repo: str):
    print("\n[인스타그램] Meta 앱 시크릿 코드, 그래프 API 탐색기에서 만든 사용자 토큰")
    app_id = META_APP_ID
    app_secret = "" if saved("IG_ACCESS_TOKEN") else ask("① Meta 앱 시크릿 코드")
    if saved("IG_ACCESS_TOKEN"):
        print("  ✅ 이미 받음 — 건너뜀")
    while app_secret and not (len(app_secret) == 32 and all(ch in "0123456789abcdef" for ch in app_secret.lower())):
        print("  ⚠ 앱 시크릿 코드는 영문·숫자 32자예요. '보기'를 눌러 ●●● 대신 실제 글자가 보일 때 복사해 주세요.")
        app_secret = ask("① Meta 앱 시크릿 코드")
    if app_secret:
        short = ask("② 그래프 API 탐색기 액세스 토큰")
        long_user = get(f"{GRAPH}/oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                        client_secret=app_secret, fb_exchange_token=short)["access_token"]
        pages = get(f"{GRAPH}/me/accounts", fields="name,access_token,instagram_business_account",
                    access_token=long_user)["data"]
        pages = [p for p in pages if p.get("instagram_business_account")]
        if not pages:
            sys.exit("❌ 인스타 비즈니스 계정이 연결된 페이스북 페이지를 찾지 못했어요. 토큰 권한(pages_show_list 등)을 확인해 주세요.")
        mine = [p for p in pages if "steady365" in p["name"].lower()]
        if len(mine) == 1:
            pages = mine
        if len(pages) > 1:
            for i, p in enumerate(pages):
                print(f"  {i + 1}. {p['name']}")
            pages = [pages[int(input("  사용할 페이지 번호: ")) - 1]]
        page = pages[0]
        ig_id = page["instagram_business_account"]["id"]
        ig = get(f"{GRAPH}/{ig_id}", fields="username", access_token=page["access_token"])
        print(f"  페이지 '{page['name']}' → 인스타 @{ig.get('username')}")
        scopes = get(f"{GRAPH}/debug_token", input_token=page["access_token"],
                     access_token=page["access_token"])["data"].get("scopes", [])
        missing = [s for s in ("instagram_manage_insights", "instagram_manage_contents") if s not in scopes]
        if missing:
            print(f"  ⚠ 토큰에 {', '.join(missing)} 권한이 빠져 있어요. 탐색기에서 권한을 추가해 다시 만들어 주세요.")
        set_secret(repo, "IG_USER_ID", ig_id)
        set_secret(repo, "IG_ACCESS_TOKEN", page["access_token"])  # 장기 사용자 토큰에서 나온 페이지 토큰은 만료 없음


def setup_rest(repo: str):

    print("\n[3/4] 쓰레드 — Threads 이용 사례 '설정' 화면의 사용자 토큰 생성기에서 만든 토큰 (60일짜리 장기 토큰)")
    long_tok = "" if saved("THREADS_ACCESS_TOKEN") else ask("Threads 사용자 토큰")
    if saved("THREADS_ACCESS_TOKEN"):
        print("  ✅ 이미 받음 — 건너뜀")
    if long_tok:
        me = get(f"{THREADS}/v1.0/me", fields="id,username", access_token=long_tok)
        print(f"  쓰레드 @{me.get('username')}")
        set_secret(repo, "THREADS_USER_ID", me["id"])
        set_secret(repo, "THREADS_ACCESS_TOKEN", long_tok)

    print("\n[4/4] 쓰레드 토큰 자동 연장용 GitHub 토큰 (Secrets 읽기·쓰기 권한의 fine-grained 토큰)")
    if pat := ask("GH_PAT"):
        set_secret(repo, "GH_PAT", pat)

    print("\n완료! GitHub → Actions → '매일 인스타·쓰레드 게시' → Run workflow 로 첫 게시를 해보세요.")


if __name__ == "__main__":
    upload_pending() if "--upload" in sys.argv else main("--ig" in sys.argv)
