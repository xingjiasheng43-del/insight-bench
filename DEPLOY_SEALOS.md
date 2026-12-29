# 循证洞察台（InsightBench v2.0）Sealos 公网部署指南

> 部署完成后，Sealos 会自动分配一个免费 HTTPS 公网域名，**直接把链接发给同学们点开即用，无需同学们装环境或配置任何 API**。

---

## 方案一（最推荐・最省心）：GitHub 自动打包镜像 → Sealos「应用管理」上线

完全不需要在你自己电脑上安装 Docker，后续改完代码只需 `git push`，Sealos 一键更新即可。

### 第 1 步：把 `insight-bench` 推到 GitHub 仓库
1. 在 GitHub 新建一个仓库（例如 `insight-bench`，**建议设为 Public**，这样打出来的镜像无需配置拉取密钥，Sealos 直接拉取）。
2. 在本地 `d:\桌面\小盛三号工作台\insight-bench` 目录下执行：
   ```powershell
   git init
   git add .
   git commit -m "InsightBench v2.0 Sealos ready"
   git branch -M main
   git remote add origin https://github.com/<你的GitHub用户名>/insight-bench.git
   git push -u origin main
   ```
3. 推送后进入 GitHub 仓库顶部 **Actions** 标签页，等待 `Build & Push InsightBench Image for Sealos` 变绿（约 2–3 分钟）。
4. 变绿后，在仓库右侧 **Packages** 里点进 `insight-bench` → `Package settings` → 确保可见性为 **Public**。
   此时你就拥有了成品镜像地址：
   ```text
   ghcr.io/<你的小写GitHub用户名>/insight-bench:latest
   ```
   > **国内极速提速可选**：如果偶尔遇到 Sealos 拉取 `ghcr.io` 偏慢，可在阿里云免费开通「容器镜像服务个人版」，并在 GitHub 仓库 `Settings → Secrets → Actions` 里填入 `ACR_NAMESPACE`、`ACR_USERNAME`、`ACR_PASSWORD`，Workflow 会自动同步推一份国内毫秒级拉取镜像 `registry.cn-hangzhou.aliyuncs.com/<命名空间>/insight-bench:latest`。

### 第 2 步：在 Sealos 控制台「应用管理 (App Launchpad)」创建应用
登录 Sealos（国内版如 `hzh.sealos.run` / `bja.sealos.run` / `cloud.sealos.run`），点击桌面图标 **「应用管理」 → 「新建应用」**，照下表逐栏填写：

| 配置栏 | 推荐填写值 | 说明 |
| :--- | :--- | :--- |
| **应用名称** | `insight-bench` | 英文小写字母与横杠 |
| **镜像名** | `ghcr.io/<你的小写用户名>/insight-bench:latest` | 选「公有镜像」 |
| **部署模式** | 固定实例，实例数 **`1`** | SQLite 单实例最稳定，切勿开多副本 |
| **CPU / 内存** | **`0.5 Core` / `1 GiB`**（同学并发多可给 `1C / 2G`） | Python + Matplotlib 画 300DPI 图建议至少 1 GiB 内存 |
| **网络配置** | 容器暴露端口 **`8000`**，开启 **「外网访问」** | 协议选 `HTTP`，Sealos 自动签发 HTTPS 公网链接 |
| **高级配置 → 本地存储（强烈建议）** | 容量 **`1 GiB`**，挂载路径 **`/app/data`** | 持久化 SQLite 数据库与用户上传文件，重启不丢数据 |

### 第 3 步：填入「环境变量」（让同学们免填 Key 满血体验 AI）
在「应用管理」的 **高级配置 → 环境变量** 中点「批量编辑 / 新增」，填入以下 6 项（以 DeepSeek 为例，通义千问/Kimi/硅基流动同样支持）：

```env
INSIGHTBENCH_DATA_DIR=/app/data
DEFAULT_LLM_BASE_URL=https://api.deepseek.com/v1
DEFAULT_LLM_API_KEY=sk-填你自己的APIKey
DEFAULT_LLM_MODEL=deepseek-chat
DAILY_FREE_QUOTA=20
DAILY_IP_QUOTA=80
SESSION_TTL_HOURS=168
```

- **如果不填 `DEFAULT_LLM_API_KEY`**：系统也会以「本地实证引擎」正常上线，所有 30 秒示例包、PDF 溯源、一键去水军、防幻觉体检、Word 报告导出全部可用！
- 填好后点击右上角 **「部署应用」**，等待约 30–60 秒状态变为 **Running**。

### 第 4 步：发链接给同学们！
在应用详情页的 **「外网地址」** 复制 Sealos 分配的 `https://xxxx.sealos...` 链接发到群里即可！

---

## 方案二（不想折腾 GitHub 镜像）：Sealos「DevBox」直接跑并一键上线

1. 在 Sealos 桌面打开 **「DevBox」 → 「新建项目」**，运行环境选 `Python 3.12`（确保同时有 Node 20+ 或手动安装），配置 `1 Core / 2 GiB`，网络开放 `8000` 端口并开启外网访问。
2. 用内置 IDE 或 SSH 把 `insight-bench` 传进去（注意先打包排除 `node_modules` 和 `.venv`）。
3. 在 DevBox 终端里直接运行我们准备好的脚本：
   ```bash
   bash deploy/sealos-entrypoint.sh
   ```
4. 预览无误后，直接点 DevBox 右上角 **「发布（Release）→ 上线」**，Sealos 会自动打包成正式镜像并托管到应用管理（同样在应用管理里挂载 `/app/data` 和填入环境变量）。

---

## 上线后 30 秒自检清单

1. 访问 `https://<你的Sealos域名>/api/health`，确认返回 `{"status":"ok","version":"2.0.0","retention_days":7}`。
2. 打开首页「项目大厅」，点击 **「青岚鲜乳茶 · 立即体验全流程」**，确认 30 秒内跑完 4 阶段 Autopilot 并顺利进入 3 视图工作台。
3. 切到「用户原声」，点 **「一键剔除水军/控评」**，确认好评率瞬间变化且图表正常。
4. 点击右上角 **「导出报告」 → 「一键导出商业 Word 报告 (.docx)」**，确认中文图表与字体渲染正常（镜像内已内置 `fonts-noto-cjk` 中文字体）。
5. 成本参考：Sealos 按量计费 `0.5C / 1G + 1G 硬盘` 通常约 **¥0.6 ~ ¥1.2 / 天**；活动结束后在「应用管理」里随时可以点「暂停」停止计费。
