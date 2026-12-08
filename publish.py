"""Meta 공식 API로 인스타그램·쓰레드에 이미지 게시물을 올린다."""
import os
import time

import requests

IG_GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
THREADS_GRAPH = "https://graph.threads.net/v1.0"


def _check(resp: requests.Response) -> dict:
    data = resp.json()
    if resp.status_code >= 400 or "error" in data:
        raise RuntimeError(f"API 오류 {resp.status_code}: {data}")
    return data


def _wait_ready(base: str, container_id: str, token: str, field: str, ready: str, timeout=300):
    deadline = time.time() + timeout
    while time.time() < deadline:
        data = _check(requests.get(f"{base}/{container_id}",
                                   params={"fields": field, "access_token": token}, timeout=30))
        status = data.get(field, "")
        if status.startswith(ready):
            return
        if status.startswith(("ERROR", "EXPIRED")):
            raise RuntimeError(f"미디어 처리 실패: {data}")
        time.sleep(5)
    raise TimeoutError("미디어 처리 대기 시간 초과")


def post_instagram(image_urls: list[str], caption: str) -> str:
    """이미지 1장이면 일반 게시물, 여러 장이면 캐러셀로 올린다."""
    user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]
    post = lambda data: _check(requests.post(f"{IG_GRAPH}/{user_id}/media", data={**data, "access_token": token}, timeout=60))["id"]
    if len(image_urls) == 1:
        container = post({"image_url": image_urls[0], "caption": caption})
    else:
        children = []
        for url in image_urls:
            cid = post({"image_url": url, "is_carousel_item": "true"})
            _wait_ready(IG_GRAPH, cid, token, "status_code", "FINISHED")
            children.append(cid)
        container = post({"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})
    _wait_ready(IG_GRAPH, container, token, "status_code", "FINISHED")
    return _check(requests.post(f"{IG_GRAPH}/{user_id}/media_publish", data={
        "creation_id": container, "access_token": token,
    }, timeout=60))["id"]


def post_threads(image_urls: list[str], text: str) -> str:
    user_id = os.environ["THREADS_USER_ID"]
    token = os.environ["THREADS_ACCESS_TOKEN"]
    post = lambda data: _check(requests.post(f"{THREADS_GRAPH}/{user_id}/threads", data={**data, "access_token": token}, timeout=60))["id"]
    if len(image_urls) == 1:
        container = post({"media_type": "IMAGE", "image_url": image_urls[0], "text": text})
    else:
        children = []
        for url in image_urls:
            cid = post({"media_type": "IMAGE", "image_url": url, "is_carousel_item": "true"})
            _wait_ready(THREADS_GRAPH, cid, token, "status", "FINISHED")
            children.append(cid)
        container = post({"media_type": "CAROUSEL", "children": ",".join(children), "text": text})
    _wait_ready(THREADS_GRAPH, container, token, "status", "FINISHED")
    return _check(requests.post(f"{THREADS_GRAPH}/{user_id}/threads_publish", data={
        "creation_id": container, "access_token": token,
    }, timeout=60))["id"]


def post_instagram_reel(video_url: str, caption: str, cover_url: str | None = None) -> str:
    """세로 영상을 릴스로 올린다 (피드에도 노출)."""
    user_id, token = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    data = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true", "access_token": token}
    if cover_url:
        data["cover_url"] = cover_url
    container = _check(requests.post(f"{IG_GRAPH}/{user_id}/media", data=data, timeout=60))["id"]
    _wait_ready(IG_GRAPH, container, token, "status_code", "FINISHED", timeout=900)  # 영상 처리는 몇 분 걸릴 수 있음
    return _check(requests.post(f"{IG_GRAPH}/{user_id}/media_publish", data={
        "creation_id": container, "access_token": token}, timeout=60))["id"]


def post_threads_video(video_url: str, text: str) -> str:
    user_id, token = os.environ["THREADS_USER_ID"], os.environ["THREADS_ACCESS_TOKEN"]
    container = _check(requests.post(f"{THREADS_GRAPH}/{user_id}/threads", data={
        "media_type": "VIDEO", "video_url": video_url, "text": text, "access_token": token}, timeout=60))["id"]
    _wait_ready(THREADS_GRAPH, container, token, "status", "FINISHED", timeout=900)
    return _check(requests.post(f"{THREADS_GRAPH}/{user_id}/threads_publish", data={
        "creation_id": container, "access_token": token}, timeout=60))["id"]


def refresh_threads_token(token: str) -> dict:
    """쓰레드 장기 토큰(60일)을 연장한다. 발급 24시간 이후부터 가능."""
    return _check(requests.get(f"{THREADS_GRAPH.rsplit('/v1.0', 1)[0]}/refresh_access_token", params={
        "grant_type": "th_refresh_token", "access_token": token,
    }, timeout=30))


def delete_instagram(media_id: str):
    return _check(requests.delete(f"{IG_GRAPH}/{media_id}",
                                  params={"access_token": os.environ["IG_ACCESS_TOKEN"]}, timeout=30))


def delete_threads(media_id: str):
    return _check(requests.delete(f"{THREADS_GRAPH}/{media_id}",
                                  params={"access_token": os.environ["THREADS_ACCESS_TOKEN"]}, timeout=30))
