from __future__ import annotations

import argparse
import logging
import sys
import time

import tomlkit
from pathlib import Path

from logger import setup_logger
from notify import send_notification
from weibo import AccountResult, Weibo

PROJECT_ROOT = Path(__file__).parent
CONFIG_PATH = PROJECT_ROOT / "accounts.toml"
EXAMPLE_PATH = PROJECT_ROOT / "accounts.example.toml"

# 由 PC 端 sync_chrome_cookie.py 写入的 cookie 文件,按账号 name 区分。
# 文件存在时优先于 accounts.toml 的 cookie 字段。
COOKIE_FILE_PATTERN = ".weibo-cookie.{name}"
COOKIE_FILE_STALE_HOURS = 36  # 超过这个时长视为陈旧,签到流程仍使用但会 warning


def _resolve_cookie(acc: dict, logger: logging.Logger) -> str | dict:
    """解析账号的 cookie 来源,优先级:.weibo-cookie.<name> 文件 > toml cookie > sub/subp。

    .weibo-cookie.<name> 文件由 PC 端 Chrome 同步脚本写入,内容为单行 cookie 字符串。
    """
    name = acc.get("name", "").strip()
    if name:
        cookie_file = PROJECT_ROOT / COOKIE_FILE_PATTERN.format(name=name)
        if cookie_file.exists():
            content = cookie_file.read_text(encoding="utf-8").strip()
            if content:
                age_hours = (time.time() - cookie_file.stat().st_mtime) / 3600
                if age_hours > COOKIE_FILE_STALE_HOURS:
                    logger.warning(
                        "%s | %s 已 %.1f 小时未更新,Chrome 同步可能停了",
                        name, cookie_file.name, age_hours,
                    )
                else:
                    logger.info("%s | 使用 %s (%.1f 小时前更新)",
                                name, cookie_file.name, age_hours)
                return content

    if "cookie" in acc:
        return acc["cookie"]
    return {"SUB": acc["sub"], "SUBP": acc["subp"]}


def load_accounts(account_uid: str | None = None) -> tuple[tomlkit.TOMLDocument, list]:
    """从 accounts.toml 加载账号配置（使用 tomlkit 保留格式）。"""
    if not CONFIG_PATH.exists():
        print("❌ 配置文件 accounts.toml 不存在！")
        print()
        print("请先创建配置文件：")
        print(f"  cp {EXAMPLE_PATH.name} accounts.toml")
        print()
        print("然后编辑 accounts.toml，填入你的微博 Cookie。")
        print("获取 Cookie 的方法请参考 README.md。")
        sys.exit(1)

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = tomlkit.load(file)

    accounts = [acc for acc in config.get("accounts", []) if acc.get("active", True)]

    if not accounts:
        print("⚠️ accounts.toml 中没有已启用的账号。")
        print("请确保至少有一个 [[accounts]] 配置项且 active = true。")
        sys.exit(1)

    if account_uid:
        accounts = [acc for acc in accounts if acc.get("uid") == account_uid]
        if not accounts:
            raise ValueError(f"未找到 uid 为 {account_uid} 的账号")

    return config, accounts


def save_accounts(config: tomlkit.TOMLDocument) -> None:
    """将配置回写到 accounts.toml，保留注释和格式。"""
    with CONFIG_PATH.open("w", encoding="utf-8") as file:
        tomlkit.dump(config, file)


def display_name(acc: dict) -> str:
    """获取账号显示名：优先 name，其次 screen_name，最后 uid。"""
    return acc.get("name") or acc.get("screen_name") or acc.get("uid", "未知")


def checkin_topics(acc: dict) -> list[str] | None:
    """Return exact topic-title allowlist for an account, if configured."""
    configured = acc.get("checkin_topics")
    if not configured:
        return None

    if isinstance(configured, str):
        values = [configured]
    else:
        values = list(configured)

    topics = [str(value).strip() for value in values if str(value).strip()]
    return topics or None


def run_checkin(config: tomlkit.TOMLDocument, accounts: list, logger) -> list[AccountResult]:
    """执行签到并返回结果。"""
    results: list[AccountResult] = []

    for acc in accounts:
        label = display_name(acc)
        logger.info("开始处理账号: %s", label)

        cookie = _resolve_cookie(acc, logger)
        weibo = Weibo(cookie)
        allowed_topics = checkin_topics(acc)
        if allowed_topics:
            logger.info("%s | 仅签到指定超话: %s", label, ", ".join(allowed_topics))

        try:
            result = weibo.start(label, allowed_topics=allowed_topics)
        except Exception as exc:
            logger.error("%s | 执行异常: %s", label, exc)
            result = AccountResult(
                name=acc.get("name", ""),
                screen_name="",
                uid=acc.get("uid", ""),
                success=False,
                cookie_expired=False,
                error=str(exc),
            )

        # 回写 uid、screen_name 和 cookie 到配置
        if result.uid:
            acc["uid"] = result.uid
        if result.screen_name:
            acc["screen_name"] = result.screen_name

        if result.success:
            updated_cookie = weibo.get_updated_cookie()
            acc["cookie"] = updated_cookie

        if result.cookie_expired:
            logger.warning("%s | Cookie 已过期，请更新", label)
        elif result.error:
            logger.error("%s | 失败: %s", label, result.error)
        else:
            # 签到汇总
            total = len(result.checkins)
            success_count = sum(1 for c in result.checkins if c.experience)
            already_count = sum(1 for c in result.checkins if not c.experience and "已签" in c.message)
            failed_count = total - success_count - already_count
            logger.info(
                "%s | 签到完成: 共 %d 个超话, 新签 %d, 已签 %d, 失败 %d",
                label, total, success_count, already_count, failed_count,
            )

            for checkin in result.checkins:
                if checkin.experience:
                    logger.info(
                        "%s | %s: +%s经验 第%s名",
                        label, checkin.title, checkin.experience, checkin.rank,
                    )
                else:
                    logger.info("%s | %s: %s", label, checkin.title, checkin.message)

        results.append(result)

    return results


def run_dry_run(config: tomlkit.TOMLDocument, accounts: list, logger) -> list[AccountResult]:
    """dry-run 模式：仅获取超话列表，不执行签到。"""
    results: list[AccountResult] = []

    for acc in accounts:
        label = display_name(acc)
        logger.info("🔍 [dry-run] 检查账号: %s", label)

        cookie = _resolve_cookie(acc, logger)
        weibo = Weibo(cookie)
        allowed_topics = checkin_topics(acc)
        if allowed_topics:
            logger.info("%s | 仅显示指定超话: %s", label, ", ".join(allowed_topics))

        try:
            result = weibo.dry_run(label, allowed_topics=allowed_topics)
        except Exception as exc:
            logger.error("%s | 执行异常: %s", label, exc)
            result = AccountResult(
                name=acc.get("name", ""),
                screen_name="",
                uid=acc.get("uid", ""),
                success=False,
                error=str(exc),
            )

        if result.cookie_expired:
            logger.warning("%s | Cookie 已过期，请更新", label)
        elif result.error:
            logger.error("%s | 失败: %s", label, result.error)
        else:
            logger.info("%s | 关注的超话 (%d 个):", label, len(result.topic_list))
            for i, topic in enumerate(result.topic_list, 1):
                logger.info("  %d. %s", i, topic["title"])

        # 回写 uid 和 screen_name（dry-run 也更新这些信息）
        if result.uid:
            acc["uid"] = result.uid
        if result.screen_name:
            acc["screen_name"] = result.screen_name

        results.append(result)

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="微博超话自动签到")
    parser.add_argument("--account", help="指定账号 uid（仅运行该账号）")
    parser.add_argument("--dry-run", action="store_true", help="仅获取超话列表，不执行签到")
    args = parser.parse_args()

    logger = setup_logger()
    logger.info("=== 微博超话签到开始 ===")

    config, accounts = load_accounts(args.account)

    if args.dry_run:
        results = run_dry_run(config, accounts, logger)
    else:
        results = run_checkin(config, accounts, logger)

    save_accounts(config)

    success = sum(1 for result in results if result.success)
    failed = sum(1 for result in results if not result.success and not result.cookie_expired)
    expired = sum(1 for result in results if result.cookie_expired)

    if args.dry_run:
        logger.info("=== dry-run 完成: 成功 %s | 失败 %s | 过期 %s ===", success, failed, expired)
    else:
        logger.info("=== 签到完成: 成功 %s | 失败 %s | 过期 %s ===", success, failed, expired)
        send_notification(results, accounts)

    # 退出码：有失败或过期时返回 1，方便 cron 等调度器判断
    if failed > 0 or expired > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
