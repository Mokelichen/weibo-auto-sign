from __future__ import annotations

import logging
import os
import re
import time
import random
from dataclasses import dataclass, field

import requests as req
from dotenv import load_dotenv

load_dotenv()

# ── 常量 ──────────────────────────────────────────────────────────────────────

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0"
)

REQUEST_TIMEOUT = 15  # 秒
CHAOHUA_TAB_ID = "231093_-_chaohua"

# 签到 API 响应码
CODE_SUCCESS = "100000"       # 签到成功
CODE_ALREADY_SIGNED = "382004"  # 今日已签

# ── 数据类 ────────────────────────────────────────────────────────────────────


@dataclass
class CheckinResult:
    """单个超话的签到结果"""
    title: str
    message: str
    experience: str = ""
    rank: str = ""


@dataclass
class AccountResult:
    """单个账号的签到汇总"""
    name: str           # 账号备注名（来自 accounts.toml）
    screen_name: str    # 微博昵称
    uid: str            # 微博 uid
    success: bool       # 整体是否成功
    cookie_expired: bool = False
    error: str = ""
    checkins: list[CheckinResult] = field(default_factory=list)
    topic_list: list[dict] = field(default_factory=list)  # dry-run 时返回超话列表


# ── 代理配置 ──────────────────────────────────────────────────────────────────

def _get_proxies() -> dict | None:
    """从环境变量读取代理配置。"""
    http_proxy = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    https_proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    if http_proxy or https_proxy:
        return {
            "http": http_proxy or https_proxy,
            "https": https_proxy or http_proxy,
        }
    return None


# ── 核心类 ────────────────────────────────────────────────────────────────────


class Weibo:
    def __init__(self, cookie):
        """
        Args:
            cookie: 可以是 dict 或 完整 cookie 字符串
                - dict: {"SUB": "...", "SUBP": "..."}
                - str: "SUB=...; SUBP=...; ALF=..."
        """
        self.session = req.Session()
        self.user_info = {}
        self.logger = logging.getLogger("weibo-checkin")

        # 支持 dict 和 string 两种格式
        if isinstance(cookie, str):
            for part in cookie.split(';'):
                if '=' in part:
                    key, value = part.split('=', 1)
                    self.session.cookies[key.strip()] = value.strip()
        else:
            self.session.cookies.update(cookie)

        self.session.headers.update(
            {
                "User-Agent": USER_AGENT,
                "accept-language": "zh-CN,zh;q=0.9",
            }
        )

        # 应用代理
        proxies = _get_proxies()
        if proxies:
            self.session.proxies.update(proxies)
            self.logger.info("已配置代理: %s", proxies.get("https") or proxies.get("http"))

    def get_updated_cookie(self) -> str:
        """获取更新后的完整 cookie 字符串"""
        return "; ".join(f"{name}={value}" for name, value in self.session.cookies.items())

    def init_session(self) -> bool:
        """更新 XSRF token，同时检测 cookie 是否过期并尝试续期。"""
        try:
            resp = self.session.get(
                "https://weibo.com",
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
                allow_redirects=True,
                timeout=REQUEST_TIMEOUT,
            )

            uid = resp.headers.get("x-log-uid")
            if not uid:
                self.logger.warning("cookie 已过期：响应中缺少 x-log-uid")
                return False

            self.user_info["uid"] = uid

            xsrf_token = self.session.cookies.get("XSRF-TOKEN")
            if not xsrf_token:
                self.logger.warning("cookie 已过期：无法获取 XSRF-TOKEN")
                return False

            self.session.headers.update({"x-xsrf-token": xsrf_token})
            return True

        except KeyError as e:
            self.logger.warning("cookie 已过期：无法获取必要的 token - %s", e)
            return False
        except req.exceptions.RequestException as e:
            self.logger.error("网络请求失败：%s", e)
            return False

    def _make_headers(self, referer: str) -> dict:
        headers = dict(self.session.headers)
        headers["referer"] = referer
        return headers

    def _is_ok(self, resp: dict) -> bool:
        return resp.get("ok") == 1

    def _fetch_topic_page(self, page: int, headers: dict) -> tuple[list[dict], int]:
        max_page = 0
        params = {"tabid": CHAOHUA_TAB_ID, "page": page}

        resp = self.session.get(
            "https://weibo.com/ajax/profile/topicContent",
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        ).json()

        if self._is_ok(resp):
            max_page = resp["data"]["max_page"]
            chaohua = resp["data"]["list"]
            return [{"title": li["title"], "chaohua_id": li["oid"].split(":")[1]} for li in chaohua], max_page

        self.logger.warning("获取超话列表第 %d 页失败: %s", page, resp)
        return [], max_page

    def get_topic_list(self) -> list[dict]:
        """获取所有关注的超话列表。

        Raises:
            RuntimeError: 获取超话列表时发生网络或解析错误
        """
        res = []
        headers = self._make_headers(f"https://weibo.com/u/page/follow/{self.user_info['uid']}/{CHAOHUA_TAB_ID}")

        try:
            result, max_page = self._fetch_topic_page(1, headers)
            res.extend(result)

            for p in range(2, max_page + 1):
                result, _ = self._fetch_topic_page(p, headers)
                res.extend(result)
        except Exception as e:
            self.logger.error("获取超话列表时出错：%s", e)
            raise RuntimeError(f"获取超话列表失败: {e}") from e

        return res

    def checkin_topic(self, chaohua_id: str, title: str) -> CheckinResult:
        self.logger.info("正在签到超话：%s", title)

        for attempt in range(2):
            try:
                url = "https://weibo.com/p/aj/general/button"
                headers = self._make_headers(f"https://weibo.com/p/{chaohua_id}/super_index")

                params = {
                    "ajwvr": "6",
                    "api": "http://i.huati.weibo.com/aj/super/checkin",
                    "texta": "签到",
                    "textb": "已签到",
                    "status": "0",
                    "id": chaohua_id,
                    "location": "page_100808_super_index",
                    "timezone": "GMT+0800",
                    "lang": "zh-cn",
                    "plat": "Win32",
                    "ua": USER_AGENT,
                    "screen": "2560*1440",
                    "__rnd": str(int(time.time() * 1000)),
                }

                raw_resp = self.session.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
                resp = raw_resp.json()

                if "code" in resp:
                    code = str(resp["code"])
                    if code == CODE_SUCCESS:
                        self.logger.info("签到结果：%s", resp['data']['tipMessage'])
                        exp_match = re.search(r"\d+", resp["data"]["tipMessage"])
                        rank_match = re.search(r"\d+", resp["data"]["alert_title"])
                        return CheckinResult(
                            title=title,
                            message=resp["data"]["tipMessage"],
                            experience=exp_match.group(0) if exp_match else "",
                            rank=rank_match.group(0) if rank_match else "",
                        )
                    elif code == CODE_ALREADY_SIGNED:
                        self.logger.info("签到结果：%s", resp['msg'])
                        return CheckinResult(title=title, message=resp["msg"])
                    else:
                        self.logger.warning("未知响应码 %s: %s", code, resp)
                        return CheckinResult(title=title, message=f"未知响应码: {code}")
                else:
                    self.logger.warning("响应中缺少 code 字段: %s", resp)
                    return CheckinResult(title=title, message="签到失败：响应格式异常")

            except Exception as e:
                if attempt == 0:
                    self.logger.warning("超话签到失败，正在重试... 原因：%s", e)
                    time.sleep(random.randint(1, 3))
                    continue
                self.logger.error("超话签到重试仍失败：%s", e)
                return CheckinResult(title=title, message="签到失败")

        return CheckinResult(title=title, message="签到失败：未知响应")

    def fetch_user_info(self) -> None:
        """获取用户昵称等信息。"""
        try:
            headers = self._make_headers(f"https://weibo.com/u/{self.user_info['uid']}")
            resp = self.session.get(
                f"https://weibo.com/ajax/profile/info?uid={self.user_info['uid']}",
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            ).json()

            if self._is_ok(resp):
                user = resp["data"]["user"]
                self.user_info["screen_name"] = user["screen_name"]
            else:
                self.logger.warning("获取用户信息失败: %s", resp)
        except Exception as e:
            self.logger.warning("获取用户信息时出错: %s", e)

    @staticmethod
    def _filter_topics(chaohua_list: list[dict], allowed_titles: list[str] | None) -> list[dict]:
        if not allowed_titles:
            return chaohua_list

        allowed = {title.strip() for title in allowed_titles if title.strip()}
        if not allowed:
            return chaohua_list

        return [topic for topic in chaohua_list if topic.get("title") in allowed]

    def dry_run(self, account_name: str, allowed_topics: list[str] | None = None) -> AccountResult:
        """dry-run 模式：初始化会话并获取超话列表，不执行签到。"""
        if not self.init_session():
            return AccountResult(
                name=account_name, screen_name="", uid="",
                success=False, cookie_expired=True, error="cookie 已过期",
            )

        self.fetch_user_info()
        screen_name = self.user_info.get("screen_name", "")

        try:
            chaohua_list = self._filter_topics(self.get_topic_list(), allowed_topics)
        except RuntimeError as e:
            return AccountResult(
                name=account_name, screen_name=screen_name,
                uid=self.user_info.get("uid", ""),
                success=False, error=str(e),
            )

        return AccountResult(
            name=account_name,
            screen_name=screen_name,
            uid=self.user_info.get("uid", ""),
            success=True,
            topic_list=chaohua_list,
        )

    def start(self, account_name: str, allowed_topics: list[str] | None = None) -> AccountResult:
        if not self.init_session():
            return AccountResult(
                name=account_name, screen_name="", uid="",
                success=False, cookie_expired=True, error="cookie 已过期",
            )

        self.fetch_user_info()
        screen_name = self.user_info.get("screen_name", "")

        try:
            chaohua_list = self._filter_topics(self.get_topic_list(), allowed_topics)
        except RuntimeError as e:
            return AccountResult(
                name=account_name, screen_name=screen_name,
                uid=self.user_info.get("uid", ""),
                success=False, error=str(e),
            )

        checkins: list[CheckinResult] = []
        for item in chaohua_list:
            time.sleep(random.randint(1, 3))
            result = self.checkin_topic(item["chaohua_id"], item["title"])
            checkins.append(result)

        return AccountResult(
            name=account_name,
            screen_name=screen_name,
            uid=self.user_info.get("uid", ""),
            success=True,
            checkins=checkins,
        )
