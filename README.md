# 6位数字 .xyz 精品域名筛选器

一次性 GitHub Actions 工作流：生成有中文寓意、数字规律的六位数字 `.xyz` 候选，调用 Spaceship 官方 API 检查可注册状态，并输出 CSV / Excel。

## 1. 配置 Spaceship API

在 Spaceship 账户的 API Manager 创建 API Key，权限只需要 `domains:read`。

在 GitHub 仓库中进入：

`Settings → Secrets and variables → Actions → New repository secret`

添加两个 Repository secrets：

- `SPACESHIP_API_KEY`
- `SPACESHIP_API_SECRET`

不要把密钥写进代码、提交到仓库或发到聊天里。

## 2. 上传并运行

把本项目全部文件上传到 GitHub 仓库根目录。工作流文件位于：

`.github/workflows/find-domains.yml`

默认 `push` 到仓库后自动运行；也可以在 `Actions → 6位数字.xyz精品域名筛选 → Run workflow` 手动启动。

## 3. 下载结果

运行完成后，在对应 Actions 运行记录页面底部的 Artifacts 下载：

- `xyz-domain-results`：包含 `available.csv`、`all_results.csv`、`candidates.csv` 和 `available.xlsx`。

`available.csv` 是优先查看的可注册名单。请在 Spaceship 网站结账前再次确认实时状态和最终价格。

## 4. 当前筛选策略

- 只生成六位数字，允许以 0 开头。
- 重点覆盖爱情/发财/顺利/长久谐音、常见数字、顺子、倒顺子、豹子、对子、ABABAB、AABBCC、ABCABC 等模式。
- 不穷举全部 1,000,000 个号码。
- 默认候选上限 12,000，可在 Actions 手动运行时调整。
- 每次 API 请求最多 20 个域名；按官方限制控制在约每秒一批，并对 429 / 临时错误重试。
- 只查询，不注册、不购买、不扣款。
- `checkTimedOut` 或其他未知状态会标为 `待复查`，不会误报为可注册。

## 5. 注意

Spaceship API 的域名可用性接口需要 `domains:read` 权限。官方 API 对批量可用性查询每次最多接受 20 个域名，并有每 30 秒 30 次的速率限制。

官方文档：https://docs.spaceship.dev/
