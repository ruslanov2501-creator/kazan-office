"""Обновление market.json через GitHub API."""
import os
import json
import base64
from pathlib import Path
from datetime import datetime

import httpx

BASE = Path(__file__).resolve().parent.parent
LOCAL_PATH = BASE / "data" / "market.json"

GITHUB_OWNER = "ruslanov2501-creator"
GITHUB_REPO = "kazan-office"
GITHUB_FILE = "data/market.json"
GITHUB_BRANCH = "main"


def _headers():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN не задан")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }


def _get_file_sha():
    url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{GITHUB_FILE}"
    r = httpx.get(url, headers=_headers(), params={"ref": GITHUB_BRANCH}, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json().get("sha")


def _push_file(text):
    sha = _get_file_sha()
    url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{GITHUB_FILE}"
    content = base64.b64encode(text.encode("utf-8")).decode("ascii")
    payload = {
        "message": f"market.json обновлён через бота {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "content": content,
        "branch": GITHUB_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    r = httpx.put(url, headers=_headers(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def update_market(new_data: dict) -> tuple[bool, str]:
    """Обновляет market.json — локально и на GitHub. Возвращает (ok, сообщение)."""
    try:
        LOCAL_PATH.parent.mkdir(exist_ok=True)
        text = json.dumps(new_data, ensure_ascii=False, indent=2)
        LOCAL_PATH.write_text(text, encoding="utf-8")
    except Exception as e:
        return False, f"Локально не сохранил: {e}"

    try:
        _push_file(text)
    except Exception as e:
        return False, f"Локально ок, но в GitHub не отправил: {e}"

    return True, "market.json обновлён и отправлен на GitHub. Render пересоберёт сайт через 1-2 минуты."


def days_until_expire():
    """Сколько дней до истечения токена. None — если дата не задана."""
    expires = os.environ.get("GITHUB_EXPIRES")
    if not expires:
        return None
    try:
        exp = datetime.strptime(expires, "%Y-%m-%d")
    except ValueError:
        return None
    return (exp - datetime.now()).days