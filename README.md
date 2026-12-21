# 个人中文技能库

日常问答直接处理。只为当前任务加载需要的说明，先用项目专用版本，同一份检查结果可以复用。

## 六个核心技能

| 技能 | 适用场景 |
| --- | --- |
| [godot-scene-art-cn](skills/engineering/godot-scene-art-cn/SKILL.md) | Godot 场景制作、离线烘焙和实机画面检查 |
| [team-progress-cn](skills/team/team-progress-cn/SKILL.md) | 按项目约定开工、查最新进度、正式提验和权限检查 |
| [diagnosing-bugs-cn](skills/engineering/diagnosing-bugs-cn/SKILL.md) | 定位原因不明的故障并复测 |
| [verify-before-done-cn](skills/engineering/verify-before-done-cn/SKILL.md) | 交付前核验，按需展开[代码审查](skills/engineering/verify-before-done-cn/references/code-review.md) |
| [research-cn](skills/engineering/research-cn/SKILL.md) | 有来源要求的技术调研与版本核对 |
| [vibe-playbook-cn](skills/team/vibe-playbook-cn/SKILL.md) | 零基础学生操作手册 |

## 四个按需技能

| 技能 | 何时启用 |
| --- | --- |
| [grill-me-cn](skills/engineering/grill-me-cn/SKILL.md) | 要先对齐重大方案或关键分歧 |
| [handoff-cn](skills/engineering/handoff-cn/SKILL.md) | 明确要求交接 |
| [tutorial-author-cn](skills/learning/tutorial-author-cn/SKILL.md) | 明确要教程或[亲自学习编程](skills/learning/tutorial-author-cn/references/mentoring.md) |
| [skill-curator-cn](skills/engineering/skill-curator-cn/SKILL.md) | 技能维护、兼容性和职责查重 |

## 项目个人记忆

[i get it](skills/engineering/i-get-it/SKILL.md) 从对话提炼用户偏好、长期目标和整体进展。新会话只读一次。上下文压缩后或明确说“这个记住”时，当前模型按[结构模板](skills/engineering/i-get-it/references/MEMORY-TEMPLATE.md)填写，按[内容规范](skills/engineering/i-get-it/references/MEMORY-WRITING.md)校对，遇到关键歧义再询问。私人记忆留在本机，不复制团队任务清单。无固定字数、后台服务或每轮调用。见[两端触发方式](skills/engineering/i-get-it/references/events.md)。

## 安装与升级

将 `skills/engineering/`、`skills/team/` 和 `skills/learning/` 中需要的技能目录复制到客户端技能目录，连同各自的脚本、模板和参考文件。按需技能的说明只在相应请求时读取。常驻规则只合入受管段落，保留其他个性化设置。

| 客户端 | 个人技能目录 | 常驻规则 |
| --- | --- | --- |
| Codex | `~/.agents/skills/` | 将[通用规则](rules/AGENTS.md)合入 `~/.codex/AGENTS.md` |
| Antigravity | `~/.gemini/config/skills/` | 将[反重力规则](rules/GEMINI.md)合入 `~/.gemini/config/GEMINI.md` |
| 其他智能体 | 客户端指定的安装位置 | 使用[通用规则](rules/AGENTS.md)和稳定的客户端名 |

每台机器和每个客户端首次用技能时检查兼容性，以后只查新增和失败项。命令见[维护说明](skills/engineering/skill-curator-cn/SKILL.md)。已打开的会话可能要新开后才刷新技能列表和常驻规则。

从旧版升级时，先备份。旧版 Windows 统计任务若已启用，先核对任务名 `Personal-Skill-Usage-Sync`、描述和脚本路径，用旧版 `install_usage_task.ps1 -Remove` 停止该任务。保留本机历史和兼容记录。用新版替换旧维护技能目录，避免遗留旧统计脚本。无需开启后台服务。旧的 `code-review-cn` 和 `coding-mentor-cn` 已并入上表的审查与带教，`wait-what-cn` 已简化为通俗表达规则，备份后移出默认发现目录即可。

## 维护依据

比较真实任务的交付质量、避免的错误、返工和等待时间。缺少可比结果时保留判断，不按调用次数淘汰。新来源按[上游记录](UPSTREAMS.md)查重。[MIT 许可](LICENSE)。[第三方原稿](skills/engineering/i-get-it/references/origins.md)保留各自的许可。
