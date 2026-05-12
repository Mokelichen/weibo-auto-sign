"""测试 main.py 模块"""
import pytest
from main import display_name


class TestDisplayName:
    """显示名称逻辑测试"""

    def test_prefer_name(self):
        """优先使用 name"""
        assert display_name({"name": "我的账号", "screen_name": "user1", "uid": "123"}) == "我的账号"

    def test_fallback_screen_name(self):
        """name 为空时使用 screen_name"""
        assert display_name({"name": "", "screen_name": "user1", "uid": "123"}) == "user1"

    def test_fallback_uid(self):
        """name 和 screen_name 都为空时使用 uid"""
        assert display_name({"name": "", "screen_name": "", "uid": "123"}) == "123"

    def test_fallback_unknown(self):
        """全部为空时返回未知"""
        assert display_name({}) == "未知"

    def test_name_none(self):
        """name 为 None 时降级"""
        assert display_name({"name": None, "screen_name": "user1"}) == "user1"
