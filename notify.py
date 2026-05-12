from __future__ import annotations

import logging
import os
from datetime import datetime

import requests
from dotenv import load_dotenv

from weibo import AccountResult

load_dotenv()

logger = logging.getLogger("weibo-checkin")

# ── 通知渠道配置 ──────────────────────────────────────────────────────────────

NOTIFY_TIMEOUT = 10  # 秒


# ── 消息格式化 ────────────────────────────────────────────────────────────────


def _format_account_detail(r: AccountResult) -> list[str]:
    """格式化单个账号的签到详情，返回行列表。"""
    lines = []
    if r.cookie_expired:
        label = r.name or r.uid or "未知"
        lines.append(f"⚠️ {label}")
        lines.append("  Cookie 已过期，请更新")
    elif not r.success:
        label = r.name or r.uid or "未知"
        lines.append(f"❌ {label}")
        lines.append(f"  {r.error or '签到失败'}")
    else:
        if r.screen_name:
            label = f"@{r.screen_name}"
        else:
            label = r.uid or "未知"
        if r.name:
            label += f" ({r.name})"
        lines.append(f"✅ {label}")
        for c in r.checkins:
            if c.experience:
                lines.append(f"  {c.title}: +{c.experience}经验 第{c.rank}名")
            else:
                lines.append(f"  {c.title}: {c.message}")
    return lines


def format_message(results: list[AccountResult]) -> tuple[str, str]:
    """格式化多个账号的签到结果为推送消息。

    Returns:
        (title, body) 元组
    """
    today = datetime.now().strftime("%Y-%m-%d")
    title = f"【微博超话签到】{today}"

    success = sum(1 for r in results if r.success)
    failed = sum(1 for r in results if not r.success and not r.cookie_expired)
    expired = sum(1 for r in results if r.cookie_expired)

    lines = [
        f"✅ 成功 {success} 个账号 | ❌ 失败 {failed} 个 | ⚠️ 过期 {expired} 个",
        "",
        "--- 详细 ---",
        "",
    ]

    for r in results:
        lines.extend(_format_account_detail(r))
        lines.append("")

    body = "\n".join(lines)
    return title, body


def format_single_message(result: AccountResult) -> tuple[str, str]:
    """格式化单个账号的签到结果为推送消息。

    Returns:
        (title, body) 元组
    """
    today = datetime.now().strftime("%Y-%m-%d")
    label = result.name or result.screen_name or result.uid or "未知"
    title = f"【微博超话签到】{label} {today}"

    lines = _format_account_detail(result)
    body = "\n".join(lines)
    return title, body


# ── 各通知渠道实现 ────────────────────────────────────────────────────────────


def _send_serverchan(title: str, body: str, key: str) -> None:
    """Server酱推送。"""
    try:
        resp = requests.post(
            f"https://sctapi.ftqq.com/{key}.send",
            data={"title": title, "desp": body},
            timeout=NOTIFY_TIMEOUT,
        )
        if resp.ok:
            logger.info("[Server酱] 推送成功")
        else:
            logger.warning("[Server酱] 推送失败: HTTP %s", resp.status_code)
    except Exception as e:
        logger.error("[Server酱] 推送异常: %s", e)


def _send_bark(title: str, body: str, bark_url: str) -> None:
    """Bark 推送（iOS）。"""
    bark_url = bark_url.rstrip("/")
    try:
        resp = requests.post(
            f"{bark_url}/",
            json={"title": title, "body": body, "group": "微博签到"},
            timeout=NOTIFY_TIMEOUT,
        )
        if resp.ok:
            logger.info("[Bark] 推送成功")
        else:
            logger.warning("[Bark] 推送失败: HTTP %s", resp.status_code)
    except Exception as e:
        logger.error("[Bark] 推送异常: %s", e)


def _send_pushplus(title: str, body: str, token: str) -> None:
    """PushPlus 推送。"""
    try:
        resp = requests.post(
            "https://www.pushplus.plus/send",
            json={"token": token, "title": title, "content": body, "template": "txt"},
            timeout=NOTIFY_TIMEOUT,
        )
        if resp.ok:
            logger.info("[PushPlus] 推送成功")
        else:
            logger.warning("[PushPlus] 推送失败: HTTP %s", resp.status_code)
    except Exception as e:
        logger.error("[PushPlus] 推送异常: %s", e)


# ── 推送调度 ──────────────────────────────────────────────────────────────────

# 渠道名 → (配置 key 名, 发送函数)
_CHANNEL_MAP = {
    "serverchan_key": _send_serverchan,
    "bark_url": _send_bark,
    "pushplus_token": _send_pushplus,
}

# .env 环境变量名 → 账号配置中的 key 名
_ENV_TO_CONFIG = {
    "SERVERCHAN_KEY": "serverchan_key",
    "BARK_URL": "bark_url",
    "PUSHPLUS_TOKEN": "pushplus_token",
}


def _get_global_notify_config() -> dict:
    """从 .env 环境变量构建全局通知配置。"""
    config = {}
    for env_key, config_key in _ENV_TO_CONFIG.items():
        value = os.getenv(env_key)
        if value:
            config[config_key] = value
    return config


def _dispatch_notify(title: str, body: str, notify_config: dict) -> None:
    """根据通知配置分发到对应渠道。"""
    for key, send_fn in _CHANNEL_MAP.items():
        value = notify_config.get(key)
        if value:
            send_fn(title, body, value)


def send_notification(results: list[AccountResult], accounts: list[dict] | None = None) -> None:
    """发送签到结果通知。

    支持两种模式：
    1. 账号级推送：accounts.toml 中配置了 [accounts.notify]，
       该账号结果单独推送到账号指定的渠道
    2. 全局推送：没有账号级配置的账号，汇总后用 .env 全局配置推送

    Args:
        results: 签到结果列表
        accounts: 对应的账号配置列表（来自 accounts.toml），可选
    """
    global_config = _get_global_notify_config()

    # 没传 accounts 或 accounts 为空 → 全部走全局（向后兼容）
    if not accounts:
        if not global_config:
            logger.info("未配置任何通知渠道，跳过推送")
            return
        title, body = format_message(results)
        _dispatch_notify(title, body, global_config)
        return

    # 有 accounts → 区分账号级和全局
    global_results = []  # 没有账号级配置的结果，汇总后全局推送

    for result, acc in zip(results, accounts):
        acc_notify = acc.get("notify")
        if acc_notify and any(acc_notify.get(k) for k in _CHANNEL_MAP):
            # 账号级推送：单独格式化并推送
            title, body = format_single_message(result)
            _dispatch_notify(title, body, acc_notify)
            label = result.name or result.uid or "未知"
            logger.info("%s | 已通过账号级渠道推送", label)
        else:
            global_results.append(result)

    # 剩余账号走全局推送
    if global_results:
        if not global_config:
            logger.info("未配置全局通知渠道，跳过剩余账号推送")
            return
        title, body = format_message(global_results)
        _dispatch_notify(title, body, global_config)
