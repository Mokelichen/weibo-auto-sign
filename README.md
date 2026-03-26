# weibo-auto-sign

微博超话自动签到工具。支持多账号批量签到，自动获取超话列表并逐个签到，签到结果通过 Server酱 推送通知。

## 功能

- 多账号批量签到，通过 `accounts.toml` 配置
- 自动分页获取全部关注的超话
- 签到失败自动重试
- 随机延迟防检测
- 自动获取微博 uid 和昵称并回写到配置文件
- Cookie 自动续期（每次运行时自动更新）
- Server酱推送签到结果（可选）
- 日志按天分割，保留 30 天

## 环境要求

- Python 3.10+
- 包管理器：`pip` 或 [uv](https://docs.astral.sh/uv/)

## 快速开始

### 1. 安装依赖

```bash
# 使用 pip
pip install -r requirements.txt

# 或使用 uv
uv sync
```

### 2. 配置账号

复制示例配置并填入你的微博 cookie：

```bash
cp accounts.example.toml accounts.toml
```

编辑 `accounts.toml`：

```toml
[[accounts]]
name = "我的账号"
# 从浏览器复制完整的 Cookie 字符串粘贴到这里
cookie = "SUB=xxx; SUBP=xxx; ALF=xxx; XSRF-TOKEN=xxx; ..."
active = true
```

> `uid` 和 `screen_name` 无需手动填写，首次运行后自动获取并回写。

**获取 Cookie 的方法：**

1. 浏览器登录 [weibo.com](https://weibo.com)
2. F12 打开开发者工具
3. **Chrome/Edge**: Application -> Cookies -> `https://weibo.com`
   **Firefox**: Storage -> Cookies -> `https://weibo.com`
4. 在右侧找到 Cookie 列表，**复制名称为 `Cookie` 的完整值**（所有 cookie 组成的字符串）
5. 粘贴到 `accounts.toml` 的 `cookie` 字段

> **提示**：也可以只复制必要的几个字段：`SUB`、`SUBP`、`ALF`、`XSRF-TOKEN`，格式为 `key=value; key2=value2`

### 3. 运行

```bash
# 所有账号
python main.py

# 指定账号（按 uid 筛选）
python main.py --account 7745196741
```

### 4. 通知配置（可选）

使用 [Server酱](https://sct.ftqq.com/) 推送签到结果：

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 SendKey：

```
SERVERCHAN_KEY=你的 SendKey
```

## 定时执行

### Windows 任务计划程序

1. Win+R 输入 `taskschd.msc`
2. 创建基本任务 -> 每天触发（建议 8:00）
3. 操作 -> 启动程序：
   - 程序：项目目录下 `python.exe`
   - 参数：`main.py`
   - 起始于：项目目录路径

### Linux crontab

```bash
# 每天 8:00 执行
0 8 * * * cd /path/to/weibo && python main.py
```

### macOS launchd

创建 `~/Library/LaunchAgents/com.weibo.checkin.plist`：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.weibo.checkin</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/path/to/main.py</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>8</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
</dict>
</plist>
```

```bash
launchctl load ~/Library/LaunchAgents/com.weibo.checkin.plist
```

## 项目结构

```
├── main.py                 # 入口，CLI 参数解析，签到流程编排
├── weibo.py                # 核心类，会话管理、API 调用、签到逻辑
├── notify.py               # Server酱推送通知
├── logger.py               # 日志配置（控制台 + 按天分割文件）
├── accounts.toml           # 账号配置（需自行创建，已 gitignore）
├── accounts.example.toml   # 账号配置示例
├── .env                    # 通知密钥（需自行创建，已 gitignore）
├── .env.example            # 通知配置示例
└── pyproject.toml          # 项目依赖
```

## 常见问题

**Cookie 过期**：如果收到「Cookie 已过期」提示，需重新从浏览器获取完整的 Cookie 字符串，更新 `accounts.toml`。程序会在每次运行时自动尝试续期 cookie，但完全过期后需要手动重新登录。

**签到失败**：程序会自动重试一次。如果仍然失败，检查网络连接或微博接口是否有变更。

**如何获取完整的 Cookie 字符串**：
- 在浏览器开发者工具的 Cookies 面板中，找到 `Cookie` 这一行的完整值
- 或者在控制台执行：`document.cookie` 获取当前页面的 cookie 字符串

## 更新日志

**v0.2.0**
- 支持使用完整的 Cookie 字符串配置，不再需要单独提取 SUB/SUBP
- Cookie 自动续期，每次运行时自动更新并保存

**v0.1.0**
- 初始版本

## 致谢

部分逻辑参考自 [arcturus-script/weibo](https://github.com/arcturus-script/weibo)。

## License

MIT
