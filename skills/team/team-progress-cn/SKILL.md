---
name: team-progress-cn
description: >-
  多人 Git 仓库零冲突进度管理与自动总看板技能。
  当用户请求“管理团队进度/统一看大家完成进度/汇报今天进度/刷新进度看板/查谁卡住了/盘点各分支合入情况”时激活。
  强制采用“一人一档 JSON（0 合并冲突）+ 证据必填校验 + Git 分支自动同步检测 + 一键生成 PROGRESS.md 与离线 HTML 看板”闭环，杜绝零散进度文档与口头报进度。
---

# 多人项目统一进度看板技能（Team Progress CN）

**核心目标**：在多人并行开发（`main` / `develop` / `feat/*`）的 Git 仓库中，让负责人与全员**一眼看清真实完成率、各分支合入状态与跨人阻塞卡点**，且合并分支时**永远不产生进度文档冲突**。

---

## 核心架构：零冲突「一人一档」模型

```text
项目根目录/
├── PROGRESS.md                     # 【自动生成】总看板（严禁手动编辑！Gitee/GitHub 首页即看）
├── tools/
│   └── build_progress_board.py     # 一键看板生成器（纯 Python 标准库，零第三方依赖）
└── docs/progress/
    ├── lead.json                   # 负责人独占修改
    ├── member1.json                # 成员 1 独占修改
    ├── member2.json                # 成员 2 独占修改
    ├── ...                         # 每位成员仅改自己的 1 个 JSON → 合并永远 0 冲突
    ├── story_scenes.json           # （可选）主线/功能矩阵逐项实机验收表，负责人维护
    └── dashboard.html              # 【自动生成】离线单文件可视化网页看板（双击浏览器筛选）
```

---

## 强制状态与证据口径（杜绝口头宣称完成）

每个任务项 `status` 必须严格使用以下 5 种枚举之一：

| `status` | 含义 | 强制校验规则 |
|---|---|---|
| `done` | ✅ 已验收 | **必填 `evidence`**（提交号 / 单测通过数 / 实机截图路径），缺证据脚本自动告警 |
| `in_review` | 🔍 待复验 | 已推功能分支或已交付样件，等待集成方/负责人实机复验 |
| `in_progress` | 🔨 开发中 | 当前正在推进 |
| `blocked` | 🚧 阻塞中 | **必填 `blocked_by`**（明确写清卡在哪个依赖、等待哪位成员），自动登上红榜 |
| `todo` | ⬜ 未开始 | 排期在后，尚未开工 |

---

## 标准执行流（按场景选择）

### 场景 A：首次在项目中搭建统一进度看板
1. **先盘点真实基线**（严禁拍脑袋填假数据）：
   - 运行 `git fetch --all --prune`、`git branch -a -v` 与 `git rev-list --count develop..origin/feat/<分支>`，查清各成员真实提交与未合入状态；
   - 读取项目分工文档与里程碑验收清单。
2. **创建数据源与生成器**：
   - 在 `docs/progress/` 下为负责人与每位成员各建 1 份 JSON（结构见下方模板）；
   - 复制本技能附带的 `scripts/build_progress_board.py` 到项目 `tools/build_progress_board.py`（按项目成员文件列表微调 `MEMBER_FILES`）；
   - 运行 `python tools/build_progress_board.py`，确认 0 警告并生成 `PROGRESS.md` 与 `docs/progress/dashboard.html`。
3. **写入团队协作规范（如 `AGENTS.md`）**：
   - 将 `docs/progress/member<N>.json` 划入对应成员独占写入目录；
   - 明确禁止成员在 `docs/` 下各自新建零散的进度报告 `.md`，禁止手改 `PROGRESS.md`。

### 场景 B：成员汇报或更新自己的进度
1. 仅编辑自己对应的 `docs/progress/<角色>.json`（绝不碰他人 JSON，不手改 `PROGRESS.md`）；
2. 更新 `updated_at`、`next_focus` 与对应任务的 `status` / `evidence` / `blocked_by`；
3. 若在 `develop` 集成环境，顺手运行 `python tools/build_progress_board.py` 确认校验无警告。

### 场景 C：负责人查全队进度 / 刷新总看板 / 排查阻塞
1. 先执行 `git fetch --all --prune` 拉齐远端最新分支；
2. 运行 `python tools/build_progress_board.py` 自动刷新 `PROGRESS.md` 与 `docs/progress/dashboard.html`；
3. 向用户精炼汇报 4 项硬指标：
   - 全队任务总完成率（含 ✅ / 🔍 / 🔨 / 🚧 / ⬜ 分布）；
   - 哪些功能分支有**未合入 `develop` 的新提交**；
   - **🚧 阻塞项红榜**（谁被谁卡住，先打通哪条 P0）；
   - 附可点击链接指向 `PROGRESS.md` 与 `docs/progress/dashboard.html`。

---

## 成员 JSON 最小模板

```json
{
  "id": "member1",
  "name": "成员 1（岗位名）",
  "role": "核心职责简述",
  "branch": "feat/module-a",
  "exclusive_dir": "src/module_a/",
  "updated_at": "2026-12-20",
  "next_focus": "当前最优先推进的 1~2 件事",
  "tasks": [
    {
      "id": "M1-01",
      "title": "任务名称",
      "milestone": "W1",
      "priority": "P0",
      "status": "done",
      "evidence": "commit abc1234（单测 20/20 PASS）"
    },
    {
      "id": "M1-02",
      "title": "依赖他人的联调任务",
      "milestone": "W2",
      "priority": "P0",
      "status": "blocked",
      "blocked_by": "等待负责人接入入口派发",
      "evidence": "模块单测已过，待入口联调"
    }
  ]
}
```
