# 把项目发布到 GitHub：给 AI 代理的实操指南

这份文档来自一次真实的发布过程（一个 macOS 桌面 App，含自包含打包）。里面所有命令都跑过，
所有失败信息都是原文。写作对象是**另一个要替你干这活的 AI**，所以按"先探测、再动手、
每步验证"的顺序组织。

---

## 0. 先探测，不要先承诺

AI 最常见的错误是：还没确认环境就开始规划"我来推送"。先花 30 秒确认下面这些。

```bash
# 工具是否存在
command -v git gh ssh
git --version

# 有没有配置身份
git config --global user.name
git config --global user.email

# 有没有凭据
git config --global credential.helper
ls -la ~/.ssh 2>/dev/null

# 网络能不能到 GitHub
curl -sI https://github.com | head -1

# SSH 认证是否已通
ssh -T git@github.com
```

然后按下表判断自己处在哪种情况：

| 探测结果 | 你能做到 | 你不能做到 |
|---|---|---|
| `gh` 已登录 | 建仓库、推送、改描述、发 Release，**全自动** | — |
| SSH 免密可通 | 推送已有仓库 | 建仓库、改描述、发 Release（都要 API） |
| 只有 HTTPS + 凭据 | 推送已有仓库 | 同上 |
| 什么都没有 | 只能本地 init + commit，把命令写给人 | 任何远端操作 |

**关键认知：SSH key 只能推代码，改不了仓库元数据。** 描述、topics、Release 都需要
API token。告诉用户时要说清楚这一点，别让他以为"我配了 SSH key 就全好了"。

> 真实案例：用户问"我有 GitHub Desktop，不能用吗？"。答案是——GitHub Desktop
> 只是 Git 客户端，没有改描述/发 Release 的功能；它存的 token 在系统钥匙串里，
> 非交互进程读不出来（`security find-internet-password -w` 会被 ACL 拒绝）。

---

## 1. 整理仓库（这一步决定后面顺不顺）

### 1.1 `.gitignore` 先写，再 `git add`

```gitignore
build/
dist/
*.o
*.a
.DS_Store
*.log
*.zip
```

漏了构建产物的后果很直接：一个 89 MB 的 App bundle 进了 Git，之后每次 clone 都要拉它，
而且永远删不干净（历史里留着）。发现得晚，只能用 `git filter-repo` 重写历史。

### 1.2 扫描敏感信息

```bash
# 本机绝对路径、邮箱、用户名
grep -rn "$USER\|@.*\.com\|/Users/" --include="*.cpp" --include="*.qml" \
     --include="*.sh" --include="*.md" . | grep -v "^./build" | head

# 疑似密钥
grep -rniE "token|password|secret|api[_-]?key" --include="*.cpp" --include="*.qml" . | head
```

只扫**要提交的文件**，`build/`、`dist/` 里的生成物包含绝对路径很正常，忽略即可。

### 1.3 许可证

用户说"开源"但没说协议时，默认 **MIT**（最宽松、最常见），并在 commit 说明里点出来，
方便他反悔时替换。作者名写 `项目名 contributors` 比写个人真名安全。

### 1.4 README 的最小结构

一个能让人看懂的 README 至少要有：

```markdown
# 名字
一句话说明是什么 + 截图 + 语言切换
## 为什么做 / Why
## 功能 / What it does
## 环境要求 / Requirements
## 安装 / Install（下载 & 从源码）
## 使用 / Usage（含 CLI 示例）
## 原理 / How it works（架构图）
## 安全 / Safety（会改动硬件的项目必须有）
## 排错 / Troubleshooting
## 目录结构
## 许可证
```

双语项目推荐**单文件**（英文在前、中文在后 + 顶部锚点跳转），而不是两个文件——
两个文件最后一定会不同步。

### 1.5 大文件放 Releases，不放仓库

| 内容 | 去处 |
|---|---|
| 源码、图标、截图（几 MB） | 仓库 |
| 编译好的 App / 安装包（几十 MB） | Releases 附件 |
| 构建缓存、依赖 | `.gitignore` |

---

## 2. 认证：三条路，按环境选

### 2.1 SSH

```bash
ssh-keygen -t ed25519 -C "you@example.com"   # passphrase 留空，否则非交互推不了
pbcopy < ~/.ssh/id_ed25519.pub               # 粘贴到 GitHub → Settings → SSH keys
ssh -T git@github.com                        # 看到 "Hi <user>!" 才算通
```

**坑：22 端口被封。** 现象：

```
ssh: connect to host github.com port 22: Connection refused
```

GitHub 提供 443 端口的 SSH 入口，直接换地址即可：

```bash
ssh -T -p 443 git@ssh.github.com
git remote add origin ssh://git@ssh.github.com:443/<user>/<repo>.git
```

**坑：写不了 `known_hosts`。** 在沙箱或受限环境里 `ssh` 会报
`Could not create directory '/Users/x/.ssh'`。用一次性参数绕过，不要为此改用户配置：

```bash
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
git push -u origin main
```

### 2.2 HTTPS + Personal Access Token

适合完全不想碰 SSH 的场景。GitHub → Settings → Developer settings → PAT → 勾 `repo`。

```bash
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main      # 用户名 + token 作为密码
```

### 2.3 gh CLI 设备流（可以全自动）

`gh` 不在系统里时，不一定要 brew（brew 可能被 Xcode 许可等拦住）。直接下官方二进制：

```bash
curl -s https://api.github.com/repos/cli/cli/releases/latest \
  | python3 -c "import json,sys;d=json.load(sys.stdin);print([a['browser_download_url'] for a in d['assets'] if 'macOS_arm64' in a['name'] and a['name'].endswith('.zip')][0])"

curl -sL -o gh.zip <上面拿到的 URL>
unzip -q gh.zip && ./gh_*/bin/gh --version
```

登录用设备流，**它会打印验证码然后等待**，所以必须放后台跑：

```bash
gh auth login --hostname github.com --git-protocol ssh --web
```

```
! One-time code (8B6F-8E3D) copied to clipboard
Open this URL to continue in your web browser: https://github.com/login/device
```

AI 这里要做的是：把验证码和链接转达给用户，然后**结束当前回合**，等后台任务完成通知，
不要轮询。用户输入验证码后任务会自己结束。

**坑：写不了 `~/.config/gh`。** 授权成功但最后一步：

```
✓ Authentication complete.
mkdir /Users/xxx/.config/gh: operation not permitted
```

token 丢了，得重来。两种处理：

1. 用 `GH_CONFIG_DIR` 指到可写目录（token 会落在项目里，记得 gitignore）：
   ```bash
   GH_CONFIG_DIR="$PWD/.gh" gh auth login ...
   ```
2. 或者向运行环境申请一次更宽的写权限（如果它支持提权），并在申请理由里写清
   "auth 要写 ~/.config/gh，否则授权结果丢失"。

### 2.4 绝对不要做的事

- 不要在对话里索要 token；
- 不要 `echo $TOKEN` / 把 token 写进命令行参数（会进 shell history 和日志）；
- 需要临时用 token 时，只在同一条命令里通过变量传递，输出里不打印。

---

## 3. 建远端仓库

网页创建时要强调：**不要勾 README / .gitignore / LICENSE**，否则推送会因为历史不同而冲突。

用 gh 可以一条命令搞定：

```bash
gh repo create <name> --public --source=. --push
```

### 探测仓库状态

不确定仓库是否已存在、是否为空时，先查 ref：

```bash
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
git ls-remote ssh://git@ssh.github.com:443/<user>/<repo>.git
```

- 输出为空 → 新仓库，可以放心 `push -u`
- 有 `refs/heads/main` → 已存在内容，先 `fetch` 看差异

> 注意：GitHub 仓库名**大小写不敏感**，`fanctl` 和 `FanCtl` 会解析到同一个仓库，
> 用这个特性探测时别误判为"有两个仓库"。

---

## 4. 推送

```bash
git remote add origin ssh://git@ssh.github.com:443/<user>/<repo>.git
git push -u origin main
```

成功后**必须验证**，不要只看 push 的退出码：

```bash
git ls-remote origin          # 远端 HEAD 应该等于本地 git rev-parse HEAD
git ls-tree -r origin/main --name-only | wc -l    # 文件数符合预期
git show origin/main:README.md | head -20        # 关键文件内容确实上去了
```

---

## 5. 仓库元数据（描述、topics）

SSH 做不到，必须 gh 或 API。

```bash
gh repo edit <user>/<repo> \
  --description "一句话描述，控制在 160 字符内" \
  --add-topic macos --add-topic qt6 --add-topic cpp

# 验证
gh repo view <user>/<repo> --json description,repositoryTopics
```

`gh repo view --json` 只接受合法字段，写错会静默返回空（随后 `json.load` 报错）。
不确定时用 `gh repo view --json` 配合 `--jq` 或先查文档。

---

## 6. 发 Release

```bash
ditto -c -k --keepParent dist/App.app App.zip     # macOS 保留可执行权限和签名
gh release create v1.0.0 App.zip \
  --title "App 1.0.0" \
  --notes-file notes.md
```

验证：

```bash
gh release view v1.0.0 --json tagName,assets
```

Release notes 直接复用 `CHANGELOG.md` 的第一节，避免两处文案不一致。

### 如果产物是自包含 bundle

打包前先确认它**在干净机器上能跑**。真实踩坑：

- 用"运行时报错里找缺哪个框架"的方式补依赖，因为工具会把报错截断，漏掉一个框架；
- 结果本地能跑，拷到别的机器直接 `Cannot load library`；
- 正确做法是**静态扫描依赖图**（解析 Mach-O 的 `LC_LOAD_DYLIB`），不要靠运行时反馈。

同理，任何"打包脚本"都要在一个没有开发依赖的环境里验证一次，
本地跑通不等于可分发给别人。

---

## 7. 发布前检查清单

- [ ] `git status` 干净，没有构建产物
- [ ] 敏感信息扫描通过（路径、邮箱、token）
- [ ] `.gitignore` 覆盖 `build/` `dist/` `*.zip`
- [ ] LICENSE 存在且与用户意图一致
- [ ] README 有截图、安装、运行、许可证
- [ ] 远端 HEAD 与本地一致
- [ ] 仓库描述和 topics 已设置
- [ ] Release 附件能下载且完整
- [ ] 分发物在一台"没有开发环境"的机器/路径下验证过

---

## 8. 常见失败与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `Permission denied (publickey)` | 没配 key 或 key 没加到 GitHub | 生成并上传公钥，或换 HTTPS+PAT |
| `Connection refused` (22) | 网络封 22 | 改用 `ssh.github.com:443` |
| `Could not create directory '~/.ssh'` | 环境不允许写家目录 | `-o UserKnownHostsFile=/dev/null` |
| `src refspec main does not match any` | 还没 commit，或分支叫 master | 先 commit，`git branch -M main` |
| `failed to push some refs` | 远端有初始 commit | `git pull --rebase` 或重建空仓库 |
| push 成功但页面没更新 | 看的是缓存 / 推错分支 | `git ls-remote` 核对 HEAD |
| `mkdir ~/.config/gh: operation not permitted` | 沙箱限制 | `GH_CONFIG_DIR` 或申请写权限 |
| QML/GUI 程序"点了没反应" | 运行时错误只在终端输出 | 从终端启动二进制看 stderr |

---

## 9. 给 AI 自己的行为准则

1. **先探测再承诺。** 先说"我需要确认环境"，比说"已经帮你推好了"然后失败要好。
2. **不伪造成功。** 推送失败就明确说"没推上去"，并给出用户可复制的命令。
3. **每一步都验证。** `push` 的退出码不等于仓库里有内容，用 `ls-remote` 核对。
4. **小步提交。** 一次 commit 一件事（图标、README、打包修复分开），回滚和 review 都容易。
5. **遇到权限拒绝**，说明具体原因并申请最小权限；不要用 `chmod 777`、不要绕过。
6. **破坏性命令前先解析绝对路径**，`rm -rf` 之前打印一遍目标。
7. **不要把 secret 打印出来**，哪怕是"验证一下 token 对不对"。
8. **长任务放后台**（`gh auth login`、大文件上传），然后结束回合等通知，不要 sleep 轮询。
9. **交付物要能被独立验证**：给链接、给命令、给预期输出，让人自己能复现。
10. **写文档时用真实数字和真实报错**。"89 MB"、"QtQmlWorkerScript 缺失"比"优化了打包"
   有用得多。

---

## 附：这次发布的完整命令序列

```bash
# 1. 本地整理
cd project
printf 'build/\ndist/\n*.zip\n.DS_Store\n' > .gitignore
# 写 LICENSE / README / CHANGELOG
git init -b main
git add -A && git commit -m "Initial commit: ..."

# 2. 认证（SSH，443 端口）
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
ssh -T -p 443 git@ssh.github.com          # 期望：Hi <user>!

# 3. 远端
git ls-remote ssh://git@ssh.github.com:443/<user>/<repo>.git   # 空 = 新仓库
git remote add origin ssh://git@ssh.github.com:443/<user>/<repo>.git
git push -u origin main

# 4. gh（设备流，后台）
gh auth login --hostname github.com --git-protocol ssh --web
gh repo edit <user>/<repo> --description "..." --add-topic macos --add-topic qt6

# 5. Release
ditto -c -k --keepParent dist/App.app App.zip
gh release create v1.0.0 App.zip --title "App 1.0.0" --notes-file notes.md

# 6. 验证
git ls-remote origin
gh release view v1.0.0 --json tagName,assets
```
