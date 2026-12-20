# tgb4532 / skills — 个人中文 AI Agent 技能总仓库

一套面向 AI 编程助手（支持 Antigravity、Claude Code、Cursor、GitHub Copilot 等兼容 `SKILL.md` 规范的 Agent）的个人中文工程与学习技能库。

设计灵感源自 [`mattpocock/skills`](https://github.com/mattpocock/skills)（*Skills for Real Engineers*）、Jane Street `socratic-tutor`、GitHub `mentoring-juniors` 与 Diátaxis 文档框架：**每个 Skill 都来自真实项目开发中的痛点，按需组合、随项目成长持续迭代。**

---

## 技能清单

### 一、学习与带教（`skills/learning/`）

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`coding-mentor-cn`](./skills/learning/coding-mentor-cn/SKILL.md) | **开源项目实战导师** | 不搞脱离项目的孤立刷题，而是把技能图谱、单步追问、运行期自证实验与间隔回扣融入真实项目开发与源码研读，绝不擅自代写业务代码 |
| [`tutorial-author-cn`](./skills/learning/tutorial-author-cn/SKILL.md) | **渐进实战教程与导读作者** | 遵循 Diátaxis 四象限；采用 `v0 → v1 → v2` 渐进代码、`✍️/🧪` 标记、带行号完整文件 `diff`、跨步「🔁 前情回顾」与教学伴读级注释（方法头总览 + 块级业务注释不留白），支持把开源仓库转成中文导读课 |
| [`wait-what-cn`](./skills/learning/wait-what-cn/SKILL.md) | **去黑话降速熔断器** | 听到 AI 甩黑话或跳步听懵时一键触发：立刻退回一步，用 3～5 句大白话 + ≤ 8 行最简等价代码把眼前 1 个卡点讲透 |

### 二、工程与质量（`skills/engineering/`）

| 技能 | 定位 | 解决什么痛点 |
|---|---|---|
| [`verify-before-done-cn`](./skills/engineering/verify-before-done-cn/SKILL.md) | **实证验收门禁** | 杜绝 AI 口头宣称“已修好”：强制要求静态检查（typecheck/lint/build）、行为与安全审查、Git 洁净度三层真实证据全部达标才准判通过 |
| [`handoff-cn`](./skills/engineering/handoff-cn/SKILL.md) | **跨会话无损交接** | 跨天开发或长对话换新窗口时，基于真实 Git 状态与半成品清单生成精简交接单与一键启动词，10 秒无缝续上 |

---

## 目录结构

```text
skills/
├── README.md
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
    └── engineering/
        ├── verify-before-done-cn/
        │   └── SKILL.md
        └── handoff-cn/
            └── SKILL.md
```

---

## 安装方法

### 方式一：使用 `skills` CLI 一键安装（推荐）

```bash
npx skills add tgb4532/skills
```

### 方式二：手动复制到本地 Agent 全局技能目录

克隆仓库后，将 `skills/learning/` 和 `skills/engineering/` 下的各个技能文件夹复制到：
- **Antigravity / 通用 `.agents` 规范**：`~/.agents/skills/`（Windows：`%USERPROFILE%\.agents\skills\`）
- **Claude Code**：`~/.claude/skills/`

---

## 演进原则

- **痛点驱动**：只在真实开发项目遇到反复痛点时才新增或修改 Skill，不为了凑数量写空壳规则。
- **持续实证**：每次用完发现哪个 Skill 啰嗦或不管用，立刻精简重写并提交。

## License

[MIT](./LICENSE)
