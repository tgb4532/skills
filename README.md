# 个人中文技能库

已有信息能解决问题时直接做。优先用项目自己的技能。当前上下文中的方法仍适用就继续用，有缺口才读相应章节。用户明确要求、内容变化、原方法失效或压缩后缺少必要细节时再核对。新版本的代码仍要实际验证。

## 九个入口

| 分类 | 技能 | 用途 |
| --- | --- | --- |
| memory | [i-get-it](skills/memory/i-get-it/SKILL.md) | 理解用户、记录项目长期方向和进度、按要求交接 |
| thinking | [grill-me-cn](skills/thinking/grill-me-cn/SKILL.md) | 对齐影响方案的关键决定 |
| thinking | [research-cn](skills/thinking/research-cn/SKILL.md) | 调研和核实来源 |
| thinking | [diagnosing-bugs-cn](skills/thinking/diagnosing-bugs-cn/SKILL.md) | 定位故障并复测 |
| engineering | [godot-scene-art-cn](skills/engineering/godot-scene-art-cn/SKILL.md) | Godot 场景制作、烘焙和实机检查 |
| engineering | [verify-before-done-cn](skills/engineering/verify-before-done-cn/SKILL.md) | 工程交付核验和[代码审查](skills/engineering/verify-before-done-cn/references/code-review.md) |
| learning | [tutorial-author-cn](skills/learning/tutorial-author-cn/SKILL.md) | 技术教程、导读和[亲手编程](skills/learning/tutorial-author-cn/references/mentoring.md) |
| learning | [vibe-playbook-cn](skills/learning/vibe-playbook-cn/SKILL.md) | 零基础学生用 AI 开发的操作手册 |
| management | [skill-curator-cn](skills/management/skill-curator-cn/SKILL.md) | 技能查重、兼容检查和维护 |

## 安装与更新

将所需的技能目录连同内部文件直接放到客户端技能目录。分类只用于源码仓库。例如安装后应为 `skills/i-get-it/SKILL.md`。常驻规则只合入“个人技能约定”段，保留自己的其他配置。

| 客户端 | 技能目录 | 规则位置 |
| --- | --- | --- |
| Codex | `~/.agents/skills/` | [通用规则](rules/AGENTS.md) → `~/.codex/AGENTS.md` |
| 反重力 | `~/.gemini/config/skills/` | [反重力规则](rules/GEMINI.md) → `~/.gemini/config/GEMINI.md` |
| 其他客户端 | 对应的个人技能目录 | [通用规则](rules/AGENTS.md) |

- 每个客户端本机首次使用检查已发现技能，以后只查新增和失败项，见[维护说明](skills/management/skill-curator-cn/SKILL.md)。没有调用统计、每轮扫描或后台服务。
- 升级前备份个人定制。移出个人版 `handoff-cn` 和 `team-progress-cn`，保留项目自己的团队工具。更新 `i-get-it` 时用新目录替换旧副本，避免残留旧参考文件。不要覆盖本机私有笔记和兼容记录。新会话加载更新后的清单和规则。
- 个人记忆首次配置见 [i get it](skills/memory/i-get-it/SKILL.md)。开场读取一次。压缩交接或明确要求记住时才提供[结构模板](skills/memory/i-get-it/references/MEMORY-TEMPLATE.md)和[写作规范](skills/memory/i-get-it/references/MEMORY-WRITING.md)。不往记忆里塞技能流程或使用记录。单纯要求交接默认只在聊天中回答。

## 第一次建立个人项目记忆

在自己的项目根目录打开会话，把下面这段话发给助手。

> 请用 i get it 帮我建立这个项目的个人记忆。先看我们已有的对话。还不清楚的地方，简短问我负责什么、想交付什么、希望你怎样配合、已做到哪里。只记我确认过的长期方向和真实进展，保留已有目标。不要用团队任务表替我回答。写到本机后给我看一遍。

[上游参考与历史](UPSTREAMS.md) · [MIT 许可](LICENSE)
