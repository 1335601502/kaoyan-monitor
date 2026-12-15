# 考研政策 GitHub Actions 监测

定时抓取考研官方信息列表页，发现新公告后通过 **PushPlus 推送到微信**，同时在仓库里创建 Issue 作为备份记录。仓库里只有本目录下的 `.github`、`scripts`、`config`、`state` 和本说明，可直接作为一个公开仓库使用。

## 监测来源

默认监测以下页面（均已在本地验证为服务端 HTML，不依赖浏览器 JS）：

| 名称 | 地址 | 用途 |
|---|---|---|
| 研招网·教育部政策 | https://yz.chsi.com.cn/kyzx/jybzc/ | 年度招生管理规定、复试录取部署、专项计划等 |
| 研招网·国家政策 | https://yz.chsi.com.cn/kyzx/zcdh/ | 学位法、学科目录、研究生教育政策 |
| 研招网·考研动态 | https://yz.chsi.com.cn/kyzx/kydt/ | 各省考前提醒、考场规则、国家线/复试相关新闻 |
| 研招网·招生简章 | https://yz.chsi.com.cn/kyzx/zsjz/ | 各招生单位招生章程、简章 |
| 研招网·院校政策 | https://yz.chsi.com.cn/kyzx/yxzc/ | 各校初试科目调整、参考书变化、复试提醒 |
| 研招网·调剂信息 | https://yz.chsi.com.cn/kyzx/tjxx/ | 各校调剂公告 |
| 教育部教育考试院·研考动态 | https://yankao.neea.edu.cn/html1/category/1507/2005-1.htm | 初试时间、考试组织、招考指南 |
| 教育部文件（研究生相关） | http://www.moe.gov.cn/was5/web/search?channelid=239993 | 教育部文件兜底，标题需含“硕士/研究生/研考” |

以下页面是 JS 渲染，不适合直接抓取，默认没有加入：

- `https://yz.chsi.com.cn/sswbgg/` 网报公告
- `https://yz.chsi.com.cn/kyzx/zt/kyfs.shtml` 分数线专题
- `https://yz.chsi.com.cn/yztj/` 调剂系统状态

## 文件结构

```text
.
├─ .github/workflows/ky-monitor.yml   # 工作流
├─ config/targets.json                # 监测源配置
├─ scripts/ky_monitor.py              # 抓取、解析、比对
├─ scripts/pushplus.py                # PushPlus 接口封装
├─ scripts/push_wechat.py             # 把新公告推到微信
├─ scripts/test_pushplus.py           # 测试微信推送
├─ state/state.json                   # 自动生成的上次快照
└─ state/heartbeat.txt                # 每周自动生成的保活文件
```

## 部署到公开仓库

1. 在 GitHub 新建一个 **Public** 仓库，例如 `kaoyan-monitor`，不要勾选初始化 README（也可以勾选，后面合并即可）。
2. 把本目录的所有文件推送到仓库，注意 `.github` 是隐藏目录，不要漏掉：

   ```bash
   cd 考研监测
   git init
   git add .
   git commit -m "init kaoyan monitor"
   git branch -M main
   git remote add origin https://github.com/<你的用户名>/kaoyan-monitor.git
   git push -u origin main
   ```

3. 打开仓库 **Settings → Actions → General → Workflow permissions**，选择 **Read and write permissions**，保存。
4. 确认 **Settings → Features → Issues** 是开启状态。
5. 准备微信推送通道：
   - 用微信登录 [PushPlus](https://www.pushplus.plus/)，关注它的公众号并完成实名；
   - 在 PushPlus 页面复制 `token`；
   - 回到仓库 **Settings → Secrets and variables → Actions → New repository secret**，名称填 `PUSHPLUS_TOKEN`，值填刚复制的 token。
6. 打开 **Actions** 页，选择“考研政策监测”，点 **Run workflow**：
   - 先勾选 **发送一条微信测试消息**，运行一次，微信应收到测试消息；测试模式不会抓取网页，也不会改动状态；
   - 再取消勾选运行一次，建立初始基线。
7. 以后保持默认的定时任务即可。

第一次运行只建立基线：脚本会把各来源当前条目写入 `state/state.json` 并提交，不创建 Issue，也不推送微信。第二次起，只有出现新的链接才会推送微信并创建 Issue。

> 如果某次发现新内容时 `PUSHPLUS_TOKEN` 没有配置或 PushPlus 发送失败，工作流会失败且不会提交新状态，下一轮会重试，避免漏报。

## 通知方式

- 微信：PushPlus 把新公告标题、链接推送到微信；一次运行发现的多条内容会合并成一条消息。
- GitHub Issue：标题类似 `【考研监测】3 条新公告（2026-12-16 08:07 北京时间）`，正文按来源分组列出标题和链接，作为备份记录。
- 微博、邮箱、钉钉、飞书等其它通道没有配置；当前只使用微信 PushPlus。
- 在仓库右上角 **Watch → All Activity**，可让 GitHub 把 Issue 通知发到邮箱/App。

## 调整配置

### 修改频率

编辑 `.github/workflows/ky-monitor.yml` 中的 cron。GitHub 使用 UTC：

```yaml
- cron: "7,37 * * * *"   # 每小时 :07、:37，约每 30 分钟
```

不想那么频繁可改成 `7 */2 * * *`（每 2 小时）；12 月和复试季可改成 `*/10 * * * *`。GitHub `schedule` 的最短间隔是 5 分钟，但实际会有排队延迟。

### 增加目标院校

在 `config/targets.json` 的 `targets` 数组里加一项，例如：

```json
{
  "name": "target_school",
  "label": "目标院校研招通知",
  "url": "https://example.edu.cn/yjs/zsxx/",
  "link_regex": "https?://example\\.edu\\.cn/yjs/zsxx/.+\\.html",
  "title_filter": "硕士|研究生|复试|调剂",
  "enabled": true
}
```

说明：

- `name`：唯一标识，不要和已有项重复。
- `label`：Issue 里显示的名称。
- `url`：列表页地址。
- `link_regex`：Python 正则，匹配文章链接的**绝对 URL**。请先用浏览器打开页面，确认文章链接的固定路径特征。
- `title_filter`：可选，对标题做正则过滤；不填则不过滤。
- `enabled`：设为 `false` 可暂时停用。
- 每个来源最多保存 80 条，避免状态文件过大。

如果某院校把通知写在首页或“通知公告”列表，通常都可以用；但若页面是 JS 动态加载，或者需要登录，这个脚本抓不到。

## 公开仓库注意事项

- 公开仓库的 Actions 免费用，不消耗私有仓库额度。
- 公开仓库连续 60 天没有提交时，GitHub 会自动停用定时工作流。本工作流每周一提交一次 `state/heartbeat.txt` 保活。
- `state/state.json` 提交记录会出现在 commit 历史里，这是正常的；只在有变化时才会提交。
- 不要把个人邮箱、手机号等隐私信息写进配置或 Issue 模板。
- 如果 Fork 了别人的仓库，Fork 里的 `schedule` 默认是关闭的，需要在 Actions 里手动启用。
- 建议不要给默认分支加“禁止 Actions 推送”的保护规则，否则状态提交会失败。若必须保护，可改为只允许 `github-actions[bot]` 推送。

## 已知限制

- 这不是“秒级实时”：GitHub Actions 的 cron 本身有延迟，通常每 30 分钟一轮，遇到排队可能更久。
- GitHub 托管 runner 在海外，访问 `chsi.com.cn`、教育部网站可能偶发慢连接或超时。脚本有 3 次重试；失败时不会清空旧状态，避免整页误报。如果所有来源都失败，工作流会失败并触发 GitHub 的运行失败通知。
- 只识别“新增链接”，不识别同一链接的标题修改，也不跟踪页面条目被删除。
- 如果某来源改版，日志会出现“解析到 0 条，可能页面结构变化”，需要更新 `link_regex`。
- 首次运行不会告警，用来避免把存量文章全部当新公告。

## 本地测试

需要 Python 3.9+：

```bash
python scripts/ky_monitor.py
```

第一次运行会生成 `state/state.json`，输出“新增 0 条”；再运行一次应输出“新增 0 条”。

> 不要在本地直接运行 `scripts/ky_monitor.py` 来测试告警：它只会更新状态文件，不会发送微信，还可能让云端误以为这些内容已经推送过。测试微信请用 Actions 里的“发送一条微信测试消息”勾选项；不要手动删除 `state/state.json`，删除会重建基线并可能漏报。

测试微信推送（不要把 token 写进文件或提交到仓库）：

```bash
PUSHPLUS_TOKEN=你的token python scripts/test_pushplus.py
```

Windows PowerShell：

```powershell
$env:PUSHPLUS_TOKEN="你的token"; python scripts/test_pushplus.py
```

## 限制与费用

- GitHub 公开仓库的 Actions 分钟数免费；私有仓库免费账户通常有 2,000 分钟/月额度，当前每 30 分钟一次的频率更适合公开仓库。
- PushPlus 实名用户微信渠道免费额度为 200 条/天，当前一次运行最多合并成一条微信消息，正常使用一天远低于该额度。
- 如果某来源一次新增几十条，微信消息可能只显示前 18,000 个字符；完整列表在 Issue 中。
- GitHub 定时任务可能延迟；PushPlus 本身也可能有发送延迟。
