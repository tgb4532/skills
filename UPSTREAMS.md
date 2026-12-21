# 上游参考技能仓库清单（UPSTREAMS）

> [技能维护](skills/management/skill-curator-cn/SKILL.md)在引入新能力时查阅此表。历史名称和路径对应当时的版本，当前入口见 [README](README.md)。
> **核心原则**：**只登记、不直接全量安装**，避免几十个外部 Skill 挤占注意力或与本地 Skill 冲突。只有在本仓 Skill 解决不满意、且在真实任务中**试跑确认更好**时，才按查重门禁精选移植。

## 已登记上游仓库（可随时增删）

| 名称 | GitHub 仓库 | 擅长领域与代表技能 | 状态 | 备注 |
|---|---|---|---|---|
| `mattpocock/skills` | https://github.com/mattpocock/skills | 工程流、设计盘问、排错、TDD、学习工作区（`grill-me`、`diagnosing-bugs`、`verify-before-done`、`teach`、`wait-what`） | `启用` | 工程与学习理念核心参考源 |
| `backnotprop/pstack` | https://github.com/backnotprop/pstack | 土豆姐 `@poteto` 的 `pstack` 多 Agent 工程技能集（`/how`、`/why`、`/architect`、`/interrogate`、`unslop` 等） | `启用` | 反臃肿、硬约束与实证验收参考源 |
| `poteto/how` | https://github.com/poteto/how | 土豆姐官方代码子系统与架构深度解析（`/how`） | `启用` | 开源代码库架构拆解参考源 |
| `janestreet/agent_skills` | https://github.com/janestreet/agent_skills | 苏格拉底式诊断与 0～5 级掌握度图谱（`socratic-tutor`） | `启用` | 测验思维与掌握度标尺参考源 |

---

## 如何新增 / 管理上游仓库

- **一句话让 Agent 帮你加**：直接说 *“把 `https://github.com/<owner>/<repo>` 加进我的上游 skills 清单”*，`skill-curator-cn` 会先核验仓库是否包含可用 Skill，再更新上表。发布按本次授权执行。
- **手动编辑**：直接在上表追加一行即可；暂时不想检索某个源时，把「状态」列改为 `停用`。
- **移植溯源记录**（每次从上游吸收精华后自动记一条，防重复移植）：

| 日期 | 吸收来源 | 落盘方式 | 目标本地技能 | 吸收的核心点 |
|---|---|---|---|---|
| 2026-12-03 | `janestreet/agent_skills` | 融合 | `coding-mentor-cn` | 0～5 级技能图谱与掌握度标尺 |
| 2026-12-20 | `mattpocock/skills` | 精选移植 & 融合 | `wait-what-cn` / `grill-me-cn` / `diagnosing-bugs-cn` / `code-review-cn` / `verify-before-done-cn` / `handoff-cn` / `research-cn` / `coding-mentor-cn` | 工程流闭环、去黑话熔断器、`teach` 掌握档案 |
| 2026-12-20 | `pyverse-scene-art`（实战项目自研沉淀） | 通用化独立新增 | `godot-scene-art-cn` | 2.5D/3D 风格化场景构图与遮挡公式、可视化 `.tscn` 铁律、离线低模建模/烘焙/测量/预览通用脚本 |
| 2026-12-20 | 实战项目自研（已检视全部 4 个上游仓确认无多人分支进度看板类技能） | 独立分类新增（`skills/team/`） | `team-progress-cn` | 一人一档 JSON 零合并冲突、证据/阻塞必填校验、Git 分支合入检测、主动提验、每天首次开工查新与本机去重 |
| 2026-12-20 | 实战项目自研（已检视全部 4 个上游仓确认无零代码 Vibe Coding 保姆手册类技能） | 独立分类新增（`skills/team/`） | `vibe-playbook-cn` | 双文档分离（AI 技术蓝图 + 零代码导演手册）、两段式保底先行、按任务检索 Skill、选择专业软件并实操验证、Git 存盘/后悔药与 `.gitignore` 内部指导文档隔离 |
| 2026-12-20 | `backnotprop/pstack` (`technical-writing`) & `mattpocock/skills` (`perfect-docs`) | 路径 A 合并升级 | `tutorial-author-cn` | 零前向引用学习顺序、禁虚词写具体后果、每版可见结果，以及升级 `diff` 上方「📍 本版改了哪里」逐处改动清单 |
| 2026-12-21 | 本地使用复盘 | 精简现有能力 | `verify-before-done-cn`、`tutorial-author-cn`、`team-progress-cn`、`skill-curator-cn` | 审查和带教改为按需参考，团队入口拆分细则，通俗表达进入常驻规则。保留兼容性检查，停止使用频率采集。 |
| 2026-12-21 | `openai/codex`、`backnotprop/pstack`、`mattpocock/skills`、`anthropics/claude-plugins-official`、Task Tree | [个人记忆](skills/memory/i-get-it/SKILL.md) | `i-get-it` | 从对话提炼用户意图、决定和长期方向，按需询问。现行版本已合并手动交接，去掉上游原稿，团队进度管理留在项目内。 |

## 个人记忆的方法来源

只留固定版本的原始链接供维护时复核。客户端不加载这些文件。

- OpenAI Codex 的[记忆整理](https://github.com/openai/codex/blob/fe973433d0067549b7a9ac483af722466478017d/codex-rs/memories/write/templates/memories/consolidation.md#L335-L352)和[提问时机](https://github.com/openai/codex/blob/fe973433d0067549b7a9ac483af722466478017d/codex-rs/collaboration-mode-templates/templates/plan.md#L65-L96)。
- pstack 的[习惯提炼](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/automate-me/SKILL.md)、[恢复工作](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/recall/SKILL.md)、[反思](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/reflect/SKILL.md)和[纠正](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/correct/SKILL.md)。
- Matt Pocock 的[意图与范围](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/teach/MISSION-FORMAT.md)、[决定与术语](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling/SKILL.md)、[澄清分歧](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/grilling/SKILL.md)和[工作交接](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/handoff/SKILL.md)。
- Anthropic 的[记录会话经验](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-md-management/commands/revise-claude-md.md)。
