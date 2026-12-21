# 写作方法与五份上游原稿

## 写入与提问依据

[写作规范](MEMORY-WRITING.md)提炼了以下方法。链接仅供维护时核对，运行时不联网，也不启动上游技能。

| 参考 | 在个人项目中的取舍 |
| --- | --- |
| [Codex consolidation](https://github.com/openai/codex/blob/fe973433d0067549b7a9ac483af722466478017d/codex-rs/memories/write/templates/memories/consolidation.md#L335-L352) | 有依据才修正原结论。证据仍矛盾时保留不确定性。 |
| [Codex plan](https://github.com/openai/codex/blob/fe973433d0067549b7a9ac483af722466478017d/codex-rs/collaboration-mode-templates/templates/plan.md#L65-L96) | 先核对能查明的事实。只有决定会改变做法时才向用户确认。 |
| [pstack automate-me](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/automate-me/SKILL.md#L41-L60) | 从纠正中分辨意图、表达习惯、自主决定的边界和验证偏好。用简短问题补足关键意图。 |
| [Matt Pocock MISSION](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/teach/MISSION-FORMAT.md#L7-L23) | 追问用户真正在意的结果和原因。只保留用户自己表达的意图。 |
| [pstack recall](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/recall/SKILL.md#L30-L39) | 区分最近有效进展、遗留问题和下一步。不扫描历史会话。 |
| [Matt Pocock domain-modeling](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling/SKILL.md#L42-L58) 和 [决策格式](upstream/mattpocock/ADR-FORMAT.md) | 明确有歧义的用语。记下重要决定背后的原因和边界。 |
| [Matt Pocock grilling](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/grilling/SKILL.md#L7-L30) | 可一起决定的问题合并问，互相依赖时先问前提。个人记忆只问影响后续行动的分歧。 |
| 用户提供的 Task Tree 方法 | 可视化对话中的长期目标和整体进展，保留各分支。区分试做、方案选择和用户认可。 |

## 本地快照

这里的快照供维护者核对来源。客户端和记忆脚本只使用本技能提炼出的步骤，不加载这五份原文，也不执行其中的工具、访谈、历史扫描和团队文件修改要求。

| 来源 | 融入个人记忆的做法 |
| --- | --- |
| [reflect](upstream/backnotprop/reflect.md) | 只保留下次工作会用到的纠正。排除临时例外和已有规则。 |
| [correct](upstream/backnotprop/correct.md) | 反复犯错时写清“遇到什么情况，就怎样做”。不自行修改项目代码。 |
| [domain-modeling](upstream/mattpocock/domain-modeling.md) | 术语和计划随项目逐步确定，尚未决定的方向不填成结论。 |
| [handoff](upstream/mattpocock/handoff.md) | 区分验证点与待办。已有材料只留位置，恢复时核对时效。 |
| [revise-claude-md](upstream/anthropics/revise-claude-md.md) | 把会话里有延续价值的内容压成可执行的短句，仅保留项目私有部分。 |

## 版本与许可

原文及配套文件以原许可分发，文件名已调整以免注册为其他技能。目录内保留原作者的许可全文。两份格式示例仅供查阅。

### [backnotprop/pstack](https://github.com/backnotprop/pstack/tree/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5)

[MIT 原许可](upstream/backnotprop/LICENSE) · 固定提交 `f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5`

- [reflect.md](upstream/backnotprop/reflect.md) · [原始路径](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/reflect/SKILL.md)
- [correct.md](upstream/backnotprop/correct.md) · [原始路径](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/skills/correct/SKILL.md)
- [LICENSE](upstream/backnotprop/LICENSE) · [原始路径](https://github.com/backnotprop/pstack/blob/f2dd90409226e7c4a5e8c5d7f989ac78c5b2efe5/LICENSE)

### [mattpocock/skills](https://github.com/mattpocock/skills/tree/6634aff3416b6cd9cc6ac825ab68349096ff35eb)

[MIT 原许可](upstream/mattpocock/LICENSE) · 固定提交 `6634aff3416b6cd9cc6ac825ab68349096ff35eb`

- [domain-modeling.md](upstream/mattpocock/domain-modeling.md) · [原始路径](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling/SKILL.md)
- [handoff.md](upstream/mattpocock/handoff.md) · [原始路径](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/productivity/handoff/SKILL.md)
- [LICENSE](upstream/mattpocock/LICENSE) · [原始路径](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/LICENSE)
- [GLOSSARY-FORMAT.md](upstream/mattpocock/GLOSSARY-FORMAT.md) · [原始路径](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling/GLOSSARY-FORMAT.md)
- [ADR-FORMAT.md](upstream/mattpocock/ADR-FORMAT.md) · [原始路径](https://github.com/mattpocock/skills/blob/6634aff3416b6cd9cc6ac825ab68349096ff35eb/skills/engineering/domain-modeling/ADR-FORMAT.md)

### [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official/tree/c9308d8f85c0dd11919e9c9620743e5246980241)

[Apache-2.0 原许可](upstream/anthropics/LICENSE) · 固定提交 `c9308d8f85c0dd11919e9c9620743e5246980241`

- [revise-claude-md.md](upstream/anthropics/revise-claude-md.md) · [原始路径](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-md-management/commands/revise-claude-md.md)
- [LICENSE](upstream/anthropics/LICENSE) · [原始路径](https://github.com/anthropics/claude-plugins-official/blob/c9308d8f85c0dd11919e9c9620743e5246980241/plugins/claude-md-management/LICENSE)
