# My AI Teacher — 面向开源项目学习与开发的中文双技能套件

一套面向 AI 编程助手（支持 Antigravity、Claude Code、Cursor、GitHub Copilot 等兼容 `SKILL.md` 规范的 Agent）的中文**开源项目学习与实战带教双技能套件**。

**核心设计哲学**：不搞脱离项目的孤立刷题测验，而是把“摸底诊断、苏格拉底追问、0～5 级掌握度图谱、间隔回扣”的测验思想，**直接融入读开源源码、写项目代码、排错调试和阶段验收的真实开发流中**。

---

## 包含技能

| 技能目录 | 定位 | 核心能力 |
|---|---|---|
| [`skills/coding-mentor-cn`](./skills/coding-mentor-cn/SKILL.md) | **开源项目实战导师** | 用测验思想指导真实开发与读源码：按项目拆解 0～5 级工程技能图谱、任务包内嵌运行期自证点、4 级渐进排错引导、真实编译/测试验收 + 嵌入式复盘回扣，绝不擅自代写业务代码 |
| [`skills/tutorial-author-cn`](./skills/tutorial-author-cn/SKILL.md) | **实战教程与代码库导读作者** | 遵循 **Diátaxis 四象限**；采用 **`v0 → v1 → v2` 渐进生长代码**、**单块单概念配短例**、**`✍️/🧪` 标记 + 带行号完整 `diff`**、**跨步「🔁 前情回顾」**；支持将任意开源仓库转成中文导读课（架构图 + 文件地图 + 源码精读 + 项目实战追踪任务） |

两者组成闭环：需要补前置体系或快速吃透一个开源项目时，由 `tutorial-author-cn` 产出结构化教程/导读；进入动手改造与开发后，由 `coding-mentor-cn` 用测验思维带你边写、边排错、边把知识内化为工程能力。

---

## 目录结构

```text
my_ai_teacher/
├── README.md
├── LICENSE
└── skills/
    ├── coding-mentor-cn/
    │   ├── SKILL.md
    │   └── references/
    │       └── rubric-and-templates.md
    └── tutorial-author-cn/
        ├── SKILL.md
        └── references/
            └── diataxis-and-templates.md
```

---

## 安装方法

### 方式一：使用 `skills` CLI 一键安装（推荐）

```bash
npx skills add tgb4532/my_ai_teacher
```

### 方式二：手动复制到本地 Agent 技能目录

克隆本仓库后，将 `skills/` 下的两个文件夹复制到你所用工具的技能目录：

- **Antigravity / 通用 `.agents` 规范**：`~/.agents/skills/`（Windows：`%USERPROFILE%\.agents\skills\`）或项目根目录 `.agents/skills/`
- **Claude Code**：`~/.claude/skills/` 或项目根目录 `.claude/skills/`

---

## 使用示例

- **研读开源项目**：`用 tutorial-author-cn 把这个开源仓库做成一份中文导读课，带数据流图和改动追踪任务`
- **为做项目补技术底座**：`用 tutorial-author-cn 写一份面向本项目的 TypeScript 零基础实战教程`
- **边开发边学（测验思想驱动）**：`作为我的技术导师带我开发下一个模块，不要替我写代码，用问题和运行验证帮我真正吃透`
- **卡壳排错引导**：`我写到这里报错了，先帮我定位原因并一步步引导我修好`

---

## License

[MIT](./LICENSE)
