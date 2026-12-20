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

## 技能清单（共 13 个）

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
| [`skill-curator-cn`](./skills/engineering/skill-curator-cn/SKILL.md) | **技能策展、兼容性与使用频率** | 维护[上游清单](./UPSTREAMS.md)，首次检查全部技能，之后只检查新增或失败项，按客户端和项目生成本机离线看板 |
| [`godot-scene-art-cn`](./skills/engineering/godot-scene-art-cn/SKILL.md) | **Godot 3D 场景美术与验收** | 面向 Godot 4 风格化低模 3D 场景构建：坚持可视化 `.tscn` 优先、游玩机位看图验收与防遮挡构图，附带零依赖 Python 离线低模建模/烘焙/测量/取景通用脚本 |

### 三、团队协作（多人并行 · `skills/team/` · 2 个）

> 与上方单人开发/学习技能分离，专门面向多人多分支 Git 协同与新手团队交接交付场景。

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`team-progress-cn`](./skills/team/team-progress-cn/SKILL.md) | **多人项目进度和提交检查** | 校验个人档案与交接单目录，拦截越界改动。Godot 项目可检查交付人提供的可玩场景，验收后按编号清理。区分集成验收与分支自报，生成 `PROGRESS.md` 和离线团队看板 |
| [`vibe-playbook-cn`](./skills/team/vibe-playbook-cn/SKILL.md) | **零代码 Vibe Coding 保姆手册编写** | 面向不会写代码的新手/学生团队交付真实工程：产出“AI 技术蓝图 + 零代码导演手册”双文档，配齐 M0 旧包清理、两段式保底路线、每步【专家×模型×市场 Skill】速查、零代码分工与 `.gitignore` 内部指导隔离 |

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
    │   │   └── scripts/
    │   └── godot-scene-art-cn/
    │       ├── SKILL.md
    │       ├── references/
    │       └── scripts/
    └── team/
        ├── team-progress-cn/
        │   ├── SKILL.md
        │   └── scripts/
        └── vibe-playbook-cn/
            ├── SKILL.md
            └── references/playbook-template.md
```

---

## 安装方法

### 方式一：使用 `skills` CLI 一键安装（推荐）

```bash
npx skills add tgb4532/skills
```

### 方式二　按客户端安装

复制 `skills/learning/`、`skills/engineering/` 和 `skills/team/` 中的各个技能目录到目标安装目录。请保留各自的 scripts、references 和模板。

| 客户端 | 个人技能目录示例 | 常驻规则 |
|---|---|---|
| Codex | `~/.agents/skills/` | 将 [通用规则](rules/AGENTS.md) 合入 `~/.codex/AGENTS.md` |
| Antigravity | `~/.gemini/config/skills/` | 将 [反重力规则](rules/GEMINI.md) 合入 `~/.gemini/config/GEMINI.md` |
| Claude Code、Cursor 和其他智能体 | 客户端配置的技能目录 | 将 [通用规则](rules/AGENTS.md) 合入对应的全局指令，保留已有规则 |

常驻规则负责每轮末尾列出实际使用的技能，无调用时显示“无”。首次按智能体检查所有可发现技能，以后只验新增和上次未通过的项。稳定路径上的普通升级不会自动全量复查。已有会话可能需要新开会话加载全局规则。

### 本地自动统计

进入已安装的 `skill-curator-cn/scripts/`，先运行 `python -B -X utf8 check_skill_compat.py --client codex`，客户端名按实际替换。Windows 运行 `.\install_usage_task.ps1` 开启每 5 分钟增量同步，停用时加 `-Remove`。同一台机器只需一份任务。也可以在任何支持 Python 3.10+ 的系统运行 `python -B -X utf8 skill_usage_stats.py sync`。打开 `~/.gemini/config/local-stats/skill-usage.html` 查看本机报告。旧日志原样保留，频率统计仪表盘只使用可识别的记录。详见 [统计与兼容性说明](skills/engineering/skill-curator-cn/SKILL.md)。

---

## 演进原则

- **痛点驱动**：每个 Skill 都服务于真实开发中的高频场景，不好用就果断删改。
- **持续实证**：每次用完发现哪条规则啰嗦或不管用，立刻精简重写并提交。

## License

[MIT](./LICENSE)
