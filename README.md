# tgb4532 / skills — 个人中文 AI Agent 技能总仓库

一套面向 AI 编程助手（支持 Antigravity、Claude Code、Cursor、GitHub Copilot 等兼容 `SKILL.md` 规范的 Agent）的个人中文工程与学习技能库。

设计灵感源自 [`mattpocock/skills`](https://github.com/mattpocock/skills)（*Skills for Real Engineers*）、Jane Street `socratic-tutor`、GitHub `mentoring-juniors` 与 Diátaxis 文档框架：**每个 Skill 都来自真实项目开发中的痛点，按需组合、随项目成长持续迭代。**

---

## 协作流转全景

```mermaid
flowchart LR
  R["research-cn\n(选型前查官方最新文档)"] --> G["grill-me-cn\n(动手前盘问拍板设计)"]
  G --> M["coding-mentor-cn + tutorial-author-cn\n(按需带教/导读，亲自写代码)"]
  M <--> W["wait-what-cn\n(听懵随时退一步讲人话)"]
  M <--> D["diagnosing-bugs-cn\n(遇报错走科学破案闭环)"]
  M --> CR["code-review-cn\n(写完后双轴审查 Diff)"]
  CR --> V["verify-before-done-cn\n(跑出三层证据才准完成)"]
  V --> H["handoff-cn\n(收工或换窗口无损交接)"]
```

---

## 技能清单（共 12 个）

### 一、学习与带教（`skills/learning/` · 3 个）

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`coding-mentor-cn`](./skills/learning/coding-mentor-cn/SKILL.md) | **开源项目实战导师** | 把技能图谱、跨会话掌握档案（最近发展区定位）、单步追问、运行期自证实验与间隔回扣融入真实项目开发与源码研读，绝不擅自代写业务代码 |
| [`tutorial-author-cn`](./skills/learning/tutorial-author-cn/SKILL.md) | **渐进实战教程与导读作者** | 遵循 Diátaxis 四象限；采用 `v0 → v1 → v2` 渐进代码、`✍️/🧪` 标记、带行号完整文件 `diff`、跨步「🔁 前情回顾」与教学伴读级注释（方法头总览 + 块级业务注释不留白），支持把开源仓库转成中文导读课 |
| [`wait-what-cn`](./skills/learning/wait-what-cn/SKILL.md) | **去黑话降速熔断器** | 听到 AI 甩黑话或跳步听懵时一键触发：立刻退回一步，用 3～5 句大白话 + ≤ 8 行最简等价代码把眼前 1 个卡点讲透 |

### 二、工程与质量（单人开发 · `skills/engineering/` · 8 个）

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`research-cn`](./skills/engineering/research-cn/SKILL.md) | **带出处的权威技术调研员** | 先锁定本地真实依赖版本，优先查本地源码与官方文档，输出带原始链接且严格区分“已实测/文档声称”的选型简报，杜绝 AI 过时记忆与幻觉 API |
| [`grill-me-cn`](./skills/engineering/grill-me-cn/SKILL.md) | **设计树盘问器** | 动手写代码前先读本地代码排除废话，沿决策树逐分支单题提问（附 Tech Lead 推荐项），全部拍板后收口成简明架构决策单（ADR），防大面积返工 |
| [`diagnosing-bugs-cn`](./skills/engineering/diagnosing-bugs-cn/SKILL.md) | **科学排错闭环** | 杜绝盲猜乱改越改越乱：强制执行“原始证据 → 二分划界 → 竞争假设与只读验证 → 最小根因修复 → 回归防复发”五步循环 |
| [`code-review-cn`](./skills/engineering/code-review-cn/SKILL.md) | **双轴代码审查器** | 基于真实 `git diff` 从「规格与桌面安全边界」和「TS 严谨度与资源清理」双轴审查，按 🔴必改 / 🟡建议 / 🟢亮点 分级输出 |
| [`verify-before-done-cn`](./skills/engineering/verify-before-done-cn/SKILL.md) | **实证验收门禁** | 杜绝口头宣称“已修好”：强制要求静态检查（typecheck/lint/build）、行为与安全审查、Git 洁净度三层真实证据全部达标才准判通过 |
| [`handoff-cn`](./skills/engineering/handoff-cn/SKILL.md) | **跨会话无损交接** | 跨天开发或长对话换新窗口时，基于真实 Git 状态与半成品清单生成精简交接单与一键启动词，10 秒无缝续上 |
| [`skill-curator-cn`](./skills/engineering/skill-curator-cn/SKILL.md) | **上游寻源与精简策展员** | 动态读取 [`UPSTREAMS.md`](./UPSTREAMS.md)（可随时增删上游仓库）；对现有 Skill 不满意时去上游找灵感并先试跑，好用再经“查重合并 / 一进一出”门禁移植，防止同类 Skill 互相挤占 |
| [`godot-scene-art-cn`](./skills/engineering/godot-scene-art-cn/SKILL.md) | **Godot 3D 场景美术与验收** | 面向 Godot 4 风格化低模 3D 场景构建：坚持可视化 `.tscn` 优先、游玩机位看图验收与防遮挡构图，附带零依赖 Python 离线低模建模/烘焙/测量/取景通用脚本 |

### 三、团队协作（多人并行 · `skills/team/` · 1 个）

> 与上方单人开发/学习技能分离，专门面向多人多分支 Git 协同场景。

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`team-progress-cn`](./skills/team/team-progress-cn/SKILL.md) | **多人项目统一进度看板** | 解决多人 Git 仓库进度散落与合并冲突：强制“一人一档 JSON + 证据必填校验 + Git 分支同步检测”，一键自动生成根目录 `PROGRESS.md` 与离线可视化 HTML 看板 |

---

## 目录结构

```text
skills/
├── README.md
├── UPSTREAMS.md               # 可扩展的上游参考仓库清单（只登记、不直接全量安装）
├── rules/
│   └── GEMINI.md              # 全局常驻规则：每轮末尾标注本轮实际使用的 Skill（可复制到 ~/.gemini/config/GEMINI.md）
├── LICENSE
└── skills/
    ├── learning/
    │   ├── coding-mentor-cn/
    │   │   ├── SKILL.md
    │   │   └── references/rubric-and-templates.md
    │   ├── tutorial-author-cn/
    │   │   ├── SKILL.md
    │   │   └── references/diataxis-and-templates.md
    │   └── wait-what-cn/
    │       └── SKILL.md
    ├── engineering/
    │   ├── research-cn/
    │   │   └── SKILL.md
    │   ├── grill-me-cn/
    │   │   └── SKILL.md
    │   ├── diagnosing-bugs-cn/
    │   │   └── SKILL.md
    │   ├── code-review-cn/
    │   │   └── SKILL.md
    │   ├── verify-before-done-cn/
    │   │   └── SKILL.md
    │   ├── handoff-cn/
    │   │   └── SKILL.md
    │   ├── skill-curator-cn/
    │   │   ├── SKILL.md
    │   │   └── scripts/skill_usage_stats.py
    │   └── godot-scene-art-cn/
    │       ├── SKILL.md
    │       ├── references/
    │       └── scripts/
    └── team/
        └── team-progress-cn/
            ├── SKILL.md
            └── scripts/
```

---

## 安装方法

### 方式一：使用 `skills` CLI 一键安装（推荐）

```bash
npx skills add tgb4532/skills
```

### 方式二：手动复制到本地 Agent 全局目录

克隆仓库后：
1. 将 `skills/learning/` 和 `skills/engineering/` 下的技能文件夹复制到：
   - **Antigravity**：`~/.gemini/config/skills/`（Windows：`%USERPROFILE%\.gemini\config\skills\`）
   - **Claude Code**：`~/.claude/skills/`
2. （推荐）将 `rules/GEMINI.md` 复制到 **`~/.gemini/config/GEMINI.md`**，启用每轮末尾自动标注 `📌 本轮使用 Skill：...` 的调用追踪规则，方便持续优化迭代。

---

## 演进原则

- **痛点驱动**：每个 Skill 都服务于真实开发中的高频场景，不好用就果断删改。
- **持续实证**：每次用完发现哪条规则啰嗦或不管用，立刻精简重写并提交。

## License

[MIT](./LICENSE)
