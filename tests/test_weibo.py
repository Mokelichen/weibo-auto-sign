"""测试 weibo.py 模块"""
import pytest
from weibo import Weibo, CheckinResult, AccountResult, USER_AGENT, CODE_SUCCESS, CODE_ALREADY_SIGNED


class TestCookieParsing:
    """Cookie 解析测试"""

    def test_parse_cookie_string(self):
        """测试从字符串解析 cookie"""
        cookie_str = "SUB=abc123; SUBP=xyz789; ALF=hello"
        weibo = Weibo(cookie_str)
        assert weibo.session.cookies.get("SUB") == "abc123"
        assert weibo.session.cookies.get("SUBP") == "xyz789"
        assert weibo.session.cookies.get("ALF") == "hello"

    def test_parse_cookie_dict(self):
        """测试从 dict 解析 cookie"""
        cookie_dict = {"SUB": "abc123", "SUBP": "xyz789"}
        weibo = Weibo(cookie_dict)
        assert weibo.session.cookies.get("SUB") == "abc123"
        assert weibo.session.cookies.get("SUBP") == "xyz789"

    def test_parse_cookie_string_with_spaces(self):
        """测试 cookie 字符串中的空格处理"""
        cookie_str = "  SUB = abc123 ;  SUBP = xyz789  "
        weibo = Weibo(cookie_str)
        assert weibo.session.cookies.get("SUB") == "abc123"
        assert weibo.session.cookies.get("SUBP") == "xyz789"

    def test_parse_cookie_with_equals_in_value(self):
        """测试 cookie 值中包含等号的情况"""
        cookie_str = "SUB=abc=123=456; SUBP=xyz"
        weibo = Weibo(cookie_str)
        assert weibo.session.cookies.get("SUB") == "abc=123=456"
        assert weibo.session.cookies.get("SUBP") == "xyz"

    def test_empty_cookie_string(self):
        """测试空 cookie 字符串"""
        weibo = Weibo("")
        assert len(list(weibo.session.cookies)) == 0


class TestGetUpdatedCookie:
    """Cookie 导出测试"""

    def test_export_cookie(self):
        """测试导出 cookie 字符串"""
        weibo = Weibo({"SUB": "abc", "SUBP": "xyz"})
        result = weibo.get_updated_cookie()
        assert "SUB=abc" in result
        assert "SUBP=xyz" in result
        assert "; " in result


class TestTopicFiltering:
    """超话过滤测试"""

    def test_filter_topics_exact_title(self):
        topics = [
            {"title": "王源", "chaohua_id": "100808a"},
            {"title": "王源柏林电影节", "chaohua_id": "100808b"},
            {"title": "每日一善", "chaohua_id": "100808c"},
        ]

        result = Weibo._filter_topics(topics, ["王源"])

        assert result == [{"title": "王源", "chaohua_id": "100808a"}]

    def test_filter_topics_disabled_when_empty(self):
        topics = [{"title": "王源", "chaohua_id": "100808a"}]

        assert Weibo._filter_topics(topics, None) == topics
        assert Weibo._filter_topics(topics, []) == topics


class TestSessionHeaders:
    """会话 headers 测试"""

    def test_user_agent_set(self):
        """测试 User-Agent 正确设置"""
        weibo = Weibo("SUB=test")
        assert weibo.session.headers.get("User-Agent") == USER_AGENT

    def test_accept_language_set(self):
        """测试 Accept-Language 正确设置"""
        weibo = Weibo("SUB=test")
        assert "zh-CN" in weibo.session.headers.get("accept-language", "")


class TestDataClasses:
    """数据类测试"""

    def test_checkin_result_defaults(self):
        """测试 CheckinResult 默认值"""
        result = CheckinResult(title="测试超话", message="签到成功")
        assert result.title == "测试超话"
        assert result.message == "签到成功"
        assert result.experience == ""
        assert result.rank == ""

    def test_checkin_result_with_experience(self):
        """测试包含经验值的签到结果"""
        result = CheckinResult(title="测试", message="签到成功", experience="100", rank="1")
        assert result.experience == "100"
        assert result.rank == "1"

    def test_account_result_defaults(self):
        """测试 AccountResult 默认值"""
        result = AccountResult(name="测试", screen_name="test", uid="123", success=True)
        assert result.cookie_expired is False
        assert result.error == ""
        assert result.checkins == []
        assert result.topic_list == []

    def test_account_result_expired(self):
        """测试 cookie 过期的结果"""
        result = AccountResult(
            name="测试", screen_name="", uid="",
            success=False, cookie_expired=True, error="cookie 已过期",
        )
        assert result.cookie_expired is True
        assert result.success is False


class TestConstants:
    """常量测试"""

    def test_response_codes(self):
        """测试响应码常量"""
        assert CODE_SUCCESS == "100000"
        assert CODE_ALREADY_SIGNED == "382004"

    def test_user_agent_not_empty(self):
        """测试 User-Agent 不为空"""
        assert len(USER_AGENT) > 0
        assert "Mozilla" in USER_AGENT
