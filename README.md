# weibo-auto-sign

微博超话自动签到工具。支持多账号批量签到，自动获取超话列表并逐个签到，签到结果通过多种渠道推送通知。

## 功能

- 多账号批量签到，通过 `accounts.toml` 配置
- 自动分页获取全部关注的超话
- 签到失败自动重试
- 随机延迟防检测
- 自动获取微博 uid 和昵称并回写到配置文件
- Cookie 自动续期（每次运行时自动更新）
- 多通知渠道：Server酱、Bark、PushPlus（可选，支持同时启用多个）
- 日志按天分割，保留 30 天
- `--dry-run` 模式预览超话列表
- 退出码支持，方便定时任务判断运行结果
- 代理支持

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

# 预览模式（仅获取超话列表，不签到）
python main.py --dry-run
```

### 4. 通知配置（可选）

支持多种通知渠道，可同时启用多个：

```bash
cp .env.example .env
```

编辑 `.env`，按需填入对应的 key：

```bash
# Server酱（https://sct.ftqq.com/）
SERVERCHAN_KEY=你的 SendKey

# Bark（iOS 推荐，https://bark.day.app/）
BARK_URL=https://api.day.app/你的key

# PushPlus（https://www.pushplus.plus/）
PUSHPLUS_TOKEN=你的 token
```

> 只需配置你使用的渠道即可，未配置的渠道会自动跳过。

#### 账号级推送（可选）

如果你有多个账号，想把不同账号的签到结果推送到不同的设备/渠道，可以在 `accounts.toml` 中为每个账号单独配置：

```toml
[[accounts]]
name = "我的主号"
cookie = "SUB=xxx; ..."
active = true

# 主号的签到结果推送到我的 Bark
[accounts.notify]
bark_url = "https://api.day.app/my-key"

[[accounts]]
name = "帮朋友签"
cookie = "SUB=yyy; ..."
active = true

# 朋友的签到结果推送到他的 PushPlus
[accounts.notify]
pushplus_token = "friend-token"
```

> 配置了 `[accounts.notify]` 的账号会**单独推送**到账号指定的渠道；没有配置的账号会**汇总后**通过 `.env` 全局渠道推送。两者互不影响。

### 5. 代理配置（可选）

如果需要通过代理访问微博，在 `.env` 中添加：

```bash
HTTP_PROXY=http://127.0.0.1:7890
HTTPS_PROXY=http://127.0.0.1:7890
```

## 定时执行

程序支持退出码：全部成功返回 `0`，有失败或过期返回 `1`，方便调度器判断运行结果。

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
├── notify.py               # 多渠道推送通知（Server酱、Bark、PushPlus）
├── logger.py               # 日志配置（控制台 + 按天分割文件）
├── accounts.toml           # 账号配置（需自行创建，已 gitignore）
├── accounts.example.toml   # 账号配置示例
├── .env                    # 通知密钥与代理配置（需自行创建，已 gitignore）
├── .env.example            # 环境变量配置示例
├── pyproject.toml          # 项目依赖
├── requirements.txt        # pip 依赖文件
└── tests/                  # 单元测试
    ├── test_weibo.py       # 核心模块测试
    ├── test_notify.py      # 通知模块测试
    └── test_main.py        # 入口模块测试
```

## 常见问题

**Cookie 过期**：微博的 web cookie 大约 7 天就会被服务端判过期。两种应对方式：
1. 手动：每次失效后从浏览器重新复制完整 Cookie 字符串到 `accounts.toml`
2. 自动（推荐 WSL 用户，见下文「WSL 自动同步 Chrome Cookie」）

**WSL 自动同步 Chrome Cookie**

如果你在 Windows + WSL 环境，可以用一个独立的 Chrome 实例长期维护微博登录态，WSL 通过 Chrome DevTools Protocol (CDP) 拉 cookie，免去手动复制。

> **背景**：Chrome 138+ 出于安全考虑，禁止默认 user-data-dir 启动 remote debugging（防恶意软件偷 cookie），所以必须用一个独立 user-data-dir 跑专门的 Chrome 实例。这个实例只用来维护微博登录，不影响你日常用的主 Chrome。

#### 步骤 1：在 Windows 创建独立 Chrome 实例

打开命令行（cmd 或 PowerShell），创建独立 profile 目录并启动 Chrome：

```bat
mkdir C:\Users\<你的用户名>\chrome-weibo

"C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="C:\Users\<你的用户名>\chrome-weibo" --remote-debugging-port=28765 "--remote-allow-origins=*"
```

> 注意 `"--remote-allow-origins=*"` 整体加双引号，否则 PowerShell 会把 `*` 当通配符吃掉。

新打开的 Chrome 是空白的，**在里面访问 https://weibo.com 扫码登录一次**。这个 Chrome 让它常开（最小化即可），Chrome 自身会持续续期 cookie。

> 端口选 28765 是因为 9000-9999 常被 VS Code 扩展占用导致 debug 静默失败。可改其他高端口，但要和后续步骤里的端口一致。

#### 步骤 2：配置 Windows 端口转发（仅 WSL2 NAT 模式需要）

WSL2 默认 NAT 模式下，WSL 不能直接访问 Windows 上的 localhost。Chrome 149+ 用 IPv6 `[::1]` 监听 debug 端口，所以转发用 `v4tov6`。**管理员 PowerShell** 跑一次：

```powershell
netsh interface portproxy add v4tov6 listenaddress=0.0.0.0 listenport=28765 connectaddress=::1 connectport=28765
New-NetFirewallRule -DisplayName "WSL CDP 28765" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 28765 | Out-Null
```

> Win11 22H2+ 启用 WSL mirrored networking 后可跳过这步，localhost 直通。

#### 步骤 3：WSL 端验证连通性

```bash
# Windows host IP 一般是 WSL2 默认网关
ip route show | awk '/default/ {print $3}'   # 例如 172.29.16.1

# 应该能拿到 Chrome 版本 JSON
curl -s http://172.29.16.1:28765/json/version
```

如果上面命令返回 JSON，说明通路 OK。

#### 步骤 4：跑同步脚本

```bash
uv run python scripts/sync_chrome_cookie.py --account mokez --host 172.29.16.1
```

脚本会读 Chrome 当前 weibo.com 的 cookies，写到项目根目录 `.weibo-cookie.mokez`（已 gitignore）。

主程序 `main.py` 启动时若发现 `.weibo-cookie.<name>` 存在，优先用其内容，跳过 `accounts.toml` 的 cookie 字段。文件超过 36 小时未更新会打 warning。

#### 步骤 5：加 crontab 自动化

```bash
crontab -e
```

加这两行（路径换成你的项目实际路径）：

```cron
0 7 * * * cd /home/<user>/path/to/weibo-auto-sign && /home/<user>/.local/bin/uv run python scripts/sync_chrome_cookie.py --account mokez --host 172.29.16.1
0 8 * * * cd /home/<user>/path/to/weibo-auto-sign && /home/<user>/.local/bin/uv run python main.py
```

每天 7:00 同步 cookie，8:00 签到。

#### 清理（如果以后不用了）

```powershell
# 管理员 PowerShell
netsh interface portproxy delete v4tov6 listenaddress=0.0.0.0 listenport=28765
Remove-NetFirewallRule -DisplayName "WSL CDP 28765"
```

#### 故障排查

- **`curl` 返回空 / 超时**：检查 chrome-weibo 那个 Chrome 是否在运行，端口是不是被别的进程占了：
  ```powershell
  Get-NetTCPConnection -LocalPort 28765 -State Listen | Format-Table LocalAddress,LocalPort,OwningProcess
  ```
  应该看到 chrome.exe 在 `::1:28765` 监听。如果是别的进程，换端口。

- **同步脚本报 `WebSocket 403`**：Chrome 启动参数里 `--remote-allow-origins=*` 没生效（被 shell 吃了）。重启 Chrome 时整段加双引号。

- **`SUB` 是 `_2AkM...` 开头**：那是游客 SUB，说明 chrome-weibo 实例没真的登录微博。在它里面手动访问 weibo.com 重新扫码。

**签到失败**：程序会自动重试一次。如果仍然失败，检查网络连接或微博接口是否有变更。

**配置文件不存在**：首次运行前需要创建 `accounts.toml`，程序会给出明确的提示和操作指引。

**如何获取完整的 Cookie 字符串**：
- 在浏览器开发者工具的 Cookies 面板中，找到 `Cookie` 这一行的完整值
- 或者在控制台执行：`document.cookie` 获取当前页面的 cookie 字符串

**如何预览要签到的超话**：使用 `python main.py --dry-run` 仅获取超话列表而不执行签到，可用于验证配置是否正确。

## 运行测试

```bash
# 安装开发依赖
pip install pytest

# 运行测试
pytest tests/ -v
```

## 更新日志

**v0.4.0**
- 新增 WSL + Chrome CDP 自动同步 cookie 方案，彻底解决 7 天 Cookie 失效问题
- 新增 `scripts/sync_chrome_cookie.py`：通过 Chrome DevTools Protocol 从独立 Chrome 实例读 cookie，写到 `.weibo-cookie.<account>`
- `main.py` 加载 cookie 时优先读 `.weibo-cookie.<account>`，回退到 `accounts.toml` 的 cookie 字段
- README 新增「WSL 自动同步 Chrome Cookie」详细配置指引

**v0.3.0**
- 新增 `--dry-run` 模式，预览超话列表不签到
- 新增多通知渠道支持：Bark（iOS）、PushPlus
- 新增代理配置支持
- 新增退出码（0=成功, 1=有失败），方便定时任务判断
- 新增签到汇总日志（每个账号签到后统计成功/已签/失败数量）
- 改进配置文件缺失时的友好提示
- 改进错误处理：未知响应码记录日志、超话列表获取失败明确报错
- 提取重复常量（User-Agent、响应码等），提升可维护性
- 所有网络请求添加超时设置
- 新增单元测试（29 个测试用例）
- 修复 Python 版本要求（>=3.10）
- 新增 requirements.txt

**v0.2.0**
- 支持使用完整的 Cookie 字符串配置，不再需要单独提取 SUB/SUBP
- Cookie 自动续期，每次运行时自动更新并保存

**v0.1.0**
- 初始版本

## 致谢

部分逻辑参考自 [arcturus-script/weibo](https://github.com/arcturus-script/weibo)。

## License

MIT
