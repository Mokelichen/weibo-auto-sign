import logging
import re
import time
import random
from dataclasses import dataclass, field

import requests as req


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
            # 解析 cookie 字符串
            for part in cookie.split(';'):
                if '=' in part:
                    key, value = part.split('=', 1)
                    self.session.cookies[key.strip()] = value.strip()
        else:
            self.session.cookies.update(cookie)

        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
                "accept-language": "zh-CN,zh;q=0.9",
            }
        )

    def get_updated_cookie(self) -> str:
        """获取更新后的完整 cookie 字符串"""
        cookies = []
        for name, value in self.session.cookies.items():
            cookies.append(f"{name}={value}")
        return "; ".join(cookies)

    def init_session(self) -> bool:
        """更新 XSRF token，同时检测 cookie 是否过期并尝试续期。"""
        try:
            resp = self.session.get(
                "https://weibo.com",
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
                allow_redirects=True,
                timeout=10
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

    def _fetch_topic_page(self, page, headers) -> tuple[list[dict], int]:
        max_page = 0
        params = {"tabid": "231093_-_chaohua", "page": page}

        resp = self.session.get("https://weibo.com/ajax/profile/topicContent", params=params, headers=headers).json()

        if self._is_ok(resp):
            max_page = resp["data"]["max_page"]
            chaohua = resp["data"]["list"]
            return [{"title": li["title"], "chaohua_id": li["oid"].split(":")[1]} for li in chaohua], max_page

        return [], max_page

    def get_topic_list(self):
        res = []
        headers = self._make_headers(f"https://weibo.com/u/page/follow/{self.user_info['uid']}/231093_-_chaohua")

        try:
            result, max_page = self._fetch_topic_page(1, headers)
            res.extend(result)

            for p in range(2, max_page + 1):
                result, _ = self._fetch_topic_page(p, headers)
                res.extend(result)
        except Exception as e:
            self.logger.error("获取超话列表时出错：%s", e)

        return res

    def checkin_topic(self, chaohua_id, title) -> CheckinResult:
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
                    "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
                    "screen": "2560*1440",
                    "__rnd": str(int(time.time() * 1000)),
                }

                raw_resp = self.session.get(url, params=params, headers=headers)
                resp = raw_resp.json()

                if "code" in resp:
                    if str(resp["code"]) == "100000":
                        self.logger.info("签到结果：%s", resp['data']['tipMessage'])
                        exp_match = re.search(r"\d+", resp["data"]["tipMessage"])
                        rank_match = re.search(r"\d+", resp["data"]["alert_title"])
                        return CheckinResult(
                            title=title,
                            message=resp["data"]["tipMessage"],
                            experience=exp_match.group(0) if exp_match else "",
                            rank=rank_match.group(0) if rank_match else "",
                        )
                    elif str(resp["code"]) == "382004":
                        self.logger.info("签到结果：%s", resp['msg'])
                        return CheckinResult(title=title, message=resp["msg"])

            except Exception as e:
                if attempt == 0:
                    self.logger.warning("超话签到失败，正在重试... 原因：%s", e)
                    time.sleep(random.randint(1, 3))
                    continue
                self.logger.error("超话签到重试仍失败：%s", e)
                return CheckinResult(title=title, message="签到失败")

        return CheckinResult(title=title, message="签到失败：未知响应")

    def fetch_user_info(self):
        headers = self._make_headers(f"https://weibo.com/u/{self.user_info['uid']}")
        resp = self.session.get(f"https://weibo.com/ajax/profile/info?uid={self.user_info['uid']}", headers=headers).json()

        if self._is_ok(resp):
            user = resp["data"]["user"]
            self.user_info.update(
                {
                    "screen_name": user["screen_name"],
                }
            )

    def start(self, account_name: str) -> AccountResult:
        if not self.init_session():
            return AccountResult(
                name=account_name,
                screen_name="",
                uid="",
                success=False,
                cookie_expired=True,
                error="cookie 已过期",
            )

        self.fetch_user_info()
        screen_name = self.user_info.get("screen_name", "")
        chaohua_list = self.get_topic_list()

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
