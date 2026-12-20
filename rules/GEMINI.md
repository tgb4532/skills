---
description: 全局常驻规则：每轮末尾标注实际使用的 Skill；新建或入库个人 Skill 前强制先查上游并按场景分目录。
---

# 全局规则

## 1. Skill 调用透明追踪

在每一轮回复的**最末尾**，固定附加 1 行简短标注（严禁虚报未实际读取或执行的 Skill）：

- 若本轮实际使用了 1 个或多个 Skill：`📌 本轮使用 Skill：<skill-name-1>（简短用途）、<skill-name-2>（简短用途）`
- 若本轮未触发任何 Skill：`📌 本轮使用 Skill：无`

## 2. 新建 / 入库 Skill 前强制先查上游与分目录

每当准备往 `D:\dev\skills` 新建、沉淀或移植任意 Skill 时，**动手写文件前必须先执行**：

1. **先查上游**：读取 `D:\dev\skills\UPSTREAMS.md`，只读检索全部 `启用` 状态的上游仓库，核查是否已有同类或更优技能（避免重复造轮子，有亮点优先借鉴并记录溯源）。
2. **查重分目录**：扫描本仓现有 Skill 防职责重叠，并按场景放进对应目录——**单人开发（`skills/learning/`、`skills/engineering/`）与多人团队协作（`skills/team/`）必须分开存放**，同步更新 `UPSTREAMS.md` 与 `README.md`。
