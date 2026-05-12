"""测试 notify.py 模块"""
from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from weibo import AccountResult, CheckinResult
from notify import (
    format_message,
    format_single_message,
    send_notification,
    _get_global_notify_config,
)


class TestFormatMessage:
    """消息格式化测试"""

    def test_all_success(self):
        """测试全部成功的格式化"""
        results = [
            AccountResult(
                name="账号1", screen_name="user1", uid="111",
                success=True,
                checkins=[
                    CheckinResult(title="超话A", message="签到成功", experience="100", rank="1"),
                    CheckinResult(title="超话B", message="今日已签到"),
                ],
            ),
        ]
        title, body = format_message(results)
        assert "微博超话签到" in title
        assert "成功 1 个账号" in body
        assert "失败 0 个" in body
        assert "@user1" in body
        assert "超话A" in body
        assert "+100经验" in body
        assert "超话B" in body

    def test_expired_account(self):
        """测试 cookie 过期的格式化"""
        results = [
            AccountResult(
                name="过期账号", screen_name="", uid="222",
                success=False, cookie_expired=True, error="cookie 已过期",
            ),
        ]
        title, body = format_message(results)
        assert "过期 1 个" in body
        assert "⚠️" in body
        assert "Cookie 已过期" in body

    def test_failed_account(self):
        """测试失败的格式化"""
        results = [
            AccountResult(
                name="失败账号", screen_name="", uid="333",
                success=False, error="网络错误",
            ),
        ]
        title, body = format_message(results)
        assert "失败 1 个" in body
        assert "❌" in body
        assert "网络错误" in body

    def test_mixed_results(self):
        """测试混合结果的格式化"""
        results = [
            AccountResult(name="成功", screen_name="ok", uid="1", success=True, checkins=[]),
            AccountResult(name="失败", screen_name="", uid="2", success=False, error="err"),
            AccountResult(name="过期", screen_name="", uid="3", success=False, cookie_expired=True),
        ]
        title, body = format_message(results)
        assert "成功 1" in body
        assert "失败 1" in body
        assert "过期 1" in body

    def test_account_without_screen_name(self):
        """测试没有昵称的账号格式化"""
        results = [
            AccountResult(
                name="", screen_name="", uid="444",
                success=True, checkins=[],
            ),
        ]
        _, body = format_message(results)
        assert "444" in body


class TestFormatSingleMessage:
    """单个账号消息格式化测试"""

    def test_single_success(self):
        """测试单个成功账号格式化"""
        result = AccountResult(
            name="我的号", screen_name="myname", uid="111",
            success=True,
            checkins=[
                CheckinResult(title="超话A", message="签到成功", experience="4", rank="1"),
            ],
        )
        title, body = format_single_message(result)
        assert "我的号" in title
        assert "@myname" in body
        assert "+4经验" in body

    def test_single_expired(self):
        """测试单个过期账号格式化"""
        result = AccountResult(
            name="过期号", screen_name="", uid="222",
            success=False, cookie_expired=True,
        )
        title, body = format_single_message(result)
        assert "过期号" in title
        assert "Cookie 已过期" in body


class TestSendNotification:
    """通知发送测试"""

    @patch.dict("os.environ", {}, clear=True)
    def test_no_channels_configured(self, caplog):
        """测试没有配置通知渠道时跳过推送"""
        import logging
        with caplog.at_level(logging.INFO, logger="weibo-checkin"):
            send_notification([
                AccountResult(name="test", screen_name="t", uid="1", success=True),
            ])
        assert "跳过推送" in caplog.text

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"SERVERCHAN_KEY": "test_key"}, clear=True)
    def test_serverchan_sends(self, mock_post):
        """测试 Server酱 推送调用"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        send_notification([
            AccountResult(name="test", screen_name="t", uid="1", success=True),
        ])

        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "sctapi.ftqq.com" in call_url
        assert "test_key" in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"BARK_URL": "https://api.day.app/test_key"}, clear=True)
    def test_bark_sends(self, mock_post):
        """测试 Bark 推送调用"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        send_notification([
            AccountResult(name="test", screen_name="t", uid="1", success=True),
        ])

        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "api.day.app" in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"PUSHPLUS_TOKEN": "pp_token"}, clear=True)
    def test_pushplus_sends(self, mock_post):
        """测试 PushPlus 推送调用"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        send_notification([
            AccountResult(name="test", screen_name="t", uid="1", success=True),
        ])

        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "pushplus.plus" in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"SERVERCHAN_KEY": "k1", "BARK_URL": "https://api.day.app/k2"}, clear=True)
    def test_multiple_channels(self, mock_post):
        """测试多渠道同时推送"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        send_notification([
            AccountResult(name="test", screen_name="t", uid="1", success=True),
        ])

        assert mock_post.call_count == 2


class TestPerAccountNotification:
    """账号级推送测试"""

    @patch("notify.requests.post")
    @patch.dict("os.environ", {}, clear=True)
    def test_account_level_bark(self, mock_post):
        """测试账号级 Bark 推送"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        results = [
            AccountResult(name="账号1", screen_name="u1", uid="1", success=True, checkins=[]),
        ]
        accounts = [
            {"name": "账号1", "notify": {"bark_url": "https://api.day.app/acc1_key"}},
        ]

        send_notification(results, accounts)

        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "acc1_key" in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"BARK_URL": "https://api.day.app/global_key"}, clear=True)
    def test_account_level_overrides_global(self, mock_post):
        """测试账号级配置覆盖全局配置"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        results = [
            AccountResult(name="账号1", screen_name="u1", uid="1", success=True, checkins=[]),
        ]
        accounts = [
            {"name": "账号1", "notify": {"bark_url": "https://api.day.app/acc1_key"}},
        ]

        send_notification(results, accounts)

        # 只调用了一次（账号级），没有用全局
        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "acc1_key" in call_url
        assert "global_key" not in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"BARK_URL": "https://api.day.app/global_key"}, clear=True)
    def test_no_account_notify_falls_back_to_global(self, mock_post):
        """测试没有账号级配置时回退到全局"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        results = [
            AccountResult(name="账号1", screen_name="u1", uid="1", success=True, checkins=[]),
        ]
        accounts = [
            {"name": "账号1"},  # 没有 notify 配置
        ]

        send_notification(results, accounts)

        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "global_key" in call_url

    @patch("notify.requests.post")
    @patch.dict("os.environ", {"PUSHPLUS_TOKEN": "global_pp"}, clear=True)
    def test_mixed_account_and_global(self, mock_post):
        """测试混合：一个走账号级，一个走全局"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        results = [
            AccountResult(name="有配置", screen_name="u1", uid="1", success=True, checkins=[]),
            AccountResult(name="无配置", screen_name="u2", uid="2", success=True, checkins=[]),
        ]
        accounts = [
            {"name": "有配置", "notify": {"bark_url": "https://api.day.app/acc1"}},
            {"name": "无配置"},
        ]

        send_notification(results, accounts)

        # 两次调用：一次账号级 Bark，一次全局 PushPlus
        assert mock_post.call_count == 2
        urls = [call[0][0] for call in mock_post.call_args_list]
        assert any("acc1" in u for u in urls)
        assert any("pushplus" in u for u in urls)

    @patch("notify.requests.post")
    @patch.dict("os.environ", {}, clear=True)
    def test_account_with_multiple_channels(self, mock_post):
        """测试单个账号配置多个推送渠道"""
        mock_resp = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        results = [
            AccountResult(name="多渠道", screen_name="u1", uid="1", success=True, checkins=[]),
        ]
        accounts = [
            {"name": "多渠道", "notify": {
                "bark_url": "https://api.day.app/k1",
                "pushplus_token": "pp_token",
            }},
        ]

        send_notification(results, accounts)

        assert mock_post.call_count == 2


class TestGetGlobalNotifyConfig:
    """全局通知配置测试"""

    @patch.dict("os.environ", {"SERVERCHAN_KEY": "sc", "BARK_URL": "bark"}, clear=True)
    def test_reads_env(self):
        config = _get_global_notify_config()
        assert config["serverchan_key"] == "sc"
        assert config["bark_url"] == "bark"
        assert "pushplus_token" not in config

    @patch.dict("os.environ", {}, clear=True)
    def test_empty_env(self):
        config = _get_global_notify_config()
        assert config == {}
