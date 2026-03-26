import argparse

import tomlkit
from pathlib import Path

from logger import setup_logger
from notify import send_notification
from weibo import AccountResult, Weibo

CONFIG_PATH = Path(__file__).parent / "accounts.toml"


def load_accounts(account_uid: str | None = None) -> tuple[tomlkit.TOMLDocument, list]:
    """从 accounts.toml 加载账号配置（使用 tomlkit 保留格式）。"""
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = tomlkit.load(file)

    accounts = [acc for acc in config.get("accounts", []) if acc.get("active", True)]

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


def run_checkin(config: tomlkit.TOMLDocument, accounts: list, logger) -> list[AccountResult]:
    """执行签到并返回结果。"""
    results: list[AccountResult] = []

    for acc in accounts:
        label = display_name(acc)
        logger.info("开始处理账号: %s", label)

        # 支持完整 cookie 字符串或传统的 sub/subp 字段
        if "cookie" in acc:
            cookie = acc["cookie"]
        else:
            cookie = {"SUB": acc["sub"], "SUBP": acc["subp"]}

        weibo = Weibo(cookie)

        try:
            result = weibo.start(label)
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
            for checkin in result.checkins:
                if checkin.experience:
                    logger.info(
                        "%s | %s: +%s经验 第%s名",
                        label,
                        checkin.title,
                        checkin.experience,
                        checkin.rank,
                    )
                else:
                    logger.info("%s | %s: %s", label, checkin.title, checkin.message)

        results.append(result)

    return results


def main() -> list[AccountResult]:
    parser = argparse.ArgumentParser(description="微博超话自动签到")
    parser.add_argument("--account", help="指定账号 uid（仅运行该账号）")
    args = parser.parse_args()

    logger = setup_logger()
    logger.info("=== 微博超话签到开始 ===")

    config, accounts = load_accounts(args.account)
    results = run_checkin(config, accounts, logger)

    save_accounts(config)

    success = sum(1 for result in results if result.success)
    failed = sum(1 for result in results if not result.success and not result.cookie_expired)
    expired = sum(1 for result in results if result.cookie_expired)
    logger.info("=== 签到完成: 成功 %s | 失败 %s | 过期 %s ===", success, failed, expired)

    send_notification(results)

    return results


if __name__ == "__main__":
    main()
