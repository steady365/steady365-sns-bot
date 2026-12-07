"""발급받은 키·토큰을 붙여넣으면 장기 토큰으로 바꾸고 GitHub Secrets에 바로 등록한다.

  python setup_secrets.py

- 입력값은 화면에 보이지 않고, 파일에도 저장하지 않습니다.
- 아무것도 입력하지 않고 Enter를 누르면 그 항목은 건너뜁니다(나중에 다시 실행해서 채워도 됨).
- 필요: gh 로그인(gh auth login), pip install requests
"""
import getpass
import subprocess
import sys

import requests

GRAPH = "https://graph.facebook.com/v23.0"
THREADS = "https://graph.threads.net"


def ask(label: str) -> str:
    return getpass.getpass(f"{label} (붙여넣고 Enter, 건너뛰려면 그냥 Enter): ").strip()


def get(url: str, **params) -> dict:
    r = requests.get(url, params=params, timeout=30)
    data = r.json()
    if r.status_code >= 400 or "error" in data:
        msg = data.get("error", {}).get("message", data) if isinstance(data, dict) else data
        sys.exit(f"\n❌ API 오류: {msg}")
    return data


def repo_name() -> str:
    out = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit("❌ 이 폴더가 GitHub 저장소와 연결돼 있지 않거나 gh 로그인이 안 돼 있어요.")
    return out.stdout.strip()


def set_secret(repo: str, name: str, value: str):
    r = subprocess.run(["gh", "secret", "set", name, "--repo", repo], input=value, text=True, capture_output=True)
    if r.returncode != 0:
        sys.exit(f"❌ {name} 등록 실패: {r.stderr.strip()}")
    print(f"  ✅ {name} 등록 완료")


def main():
    repo = repo_name()
    print(f"\n저장소: {repo}\n")

    print("[1/4] Claude API 키 (console.anthropic.com에서 만든 sk-ant-... 키)")
    if key := ask("ANTHROPIC_API_KEY"):
        set_secret(repo, "ANTHROPIC_API_KEY", key)

    print("\n[2/4] 인스타그램 — Meta 앱의 앱 ID·시크릿, 그래프 API 탐색기에서 만든 사용자 토큰")
    app_id = ask("Meta 앱 ID")
    if app_id:
        app_secret = ask("Meta 앱 시크릿")
        short = ask("그래프 API 탐색기 사용자 토큰")
        long_user = get(f"{GRAPH}/oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                        client_secret=app_secret, fb_exchange_token=short)["access_token"]
        pages = get(f"{GRAPH}/me/accounts", fields="name,access_token,instagram_business_account",
                    access_token=long_user)["data"]
        pages = [p for p in pages if p.get("instagram_business_account")]
        if not pages:
            sys.exit("❌ 인스타 비즈니스 계정이 연결된 페이스북 페이지를 찾지 못했어요. 토큰 권한(pages_show_list 등)을 확인해 주세요.")
        if len(pages) > 1:
            for i, p in enumerate(pages):
                print(f"  {i + 1}. {p['name']}")
            pages = [pages[int(input("  사용할 페이지 번호: ")) - 1]]
        page = pages[0]
        ig_id = page["instagram_business_account"]["id"]
        ig = get(f"{GRAPH}/{ig_id}", fields="username", access_token=page["access_token"])
        print(f"  페이지 '{page['name']}' → 인스타 @{ig.get('username')}")
        set_secret(repo, "IG_USER_ID", ig_id)
        set_secret(repo, "IG_ACCESS_TOKEN", page["access_token"])  # 장기 사용자 토큰에서 나온 페이지 토큰은 만료 없음

    print("\n[3/4] 쓰레드 — Threads 사용 사례의 앱 시크릿, User Token Generator에서 만든 토큰")
    th_secret = ask("Threads 앱 시크릿")
    if th_secret:
        short = ask("Threads 사용자 토큰")
        long_tok = get(f"{THREADS}/access_token", grant_type="th_exchange_token",
                       client_secret=th_secret, access_token=short)["access_token"]
        me = get(f"{THREADS}/v1.0/me", fields="id,username", access_token=long_tok)
        print(f"  쓰레드 @{me.get('username')}")
        set_secret(repo, "THREADS_USER_ID", me["id"])
        set_secret(repo, "THREADS_ACCESS_TOKEN", long_tok)

    print("\n[4/4] 쓰레드 토큰 자동 연장용 GitHub 토큰 (Secrets 읽기·쓰기 권한의 fine-grained 토큰)")
    if pat := ask("GH_PAT"):
        set_secret(repo, "GH_PAT", pat)

    print("\n완료! GitHub → Actions → '매일 인스타·쓰레드 게시' → Run workflow 로 첫 게시를 해보세요.")


if __name__ == "__main__":
    main()
