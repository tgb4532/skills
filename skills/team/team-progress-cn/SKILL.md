---
name: team-progress-cn
description: >-
  用于多人 Git 项目查进度、写个人周报、找阻塞、核对分支、刷新 PROGRESS.md 和离线团队看板。
  校验每人一份的进度 JSON，按集成基线统计验收，另列未合入自报、提交差异及待复验清单。
---

# 团队进度看板

先读项目协作规则、分工和最新验收清单。**查进度默认只读，更新档案只改本人负责的文件，刷新共享看板由集成人执行。** 任务完成率和场次通过率分开报告。

## 按问题选择操作

在项目根目录运行。下列命令使用项目入口 `tools/build_progress_board.py`。没有入口时，直接用 `python -B "<技能目录>/scripts/build_progress_board.py" --root "<项目根目录>"` 加相同参数。生成器仅依赖 Python 3.10+ 标准库，读取 Git 历史需要 Git。

| 用户需要 | 操作 |
|---|---|
| 查看当前集成进度、找阻塞 | 同步引用后运行 `python tools/build_progress_board.py --integrated --json`，不改文件 |
| 查看本地尚未提交的改动 | `python tools/build_progress_board.py --json`，结果标为工作区预览 |
| 成员填报进展 | 核实自己的任务、证据和依赖，更新档案后运行 `python tools/build_progress_board.py --check` |
| 发布共享看板 | 确认基线后运行 `python tools/build_progress_board.py --integrated`，核对并提交两个生成文件 |
| 刚把分支合入本地 develop，还未推送 | 显式加 `--integrated --base-ref develop`，生成后核对页首提交号 |
| 对照历史版本 | `--integrated --base-ref <提交号> --json`。任务和场次取自指定提交，成员分支仍取当前引用 |

查询远端进度前执行 `git fetch origin --prune`，使用项目实际远端名。同步失败时注明最近可用的本地引用和时间。生成器不会联网、切分支、合并或推送。指定基线无法解析时应先检查分支或提交号，别把工作区预览当作集成结果。

## 怎么读结果

1. 先报集成基线、提交号和两组分子分母。只有 `done` 计入已验收。项目没有逐场验收时省略该项。
2. 按优先级列阻塞，写明受影响的编号、谁需要交付什么、之后谁复验。多个事项依赖同一交付时先指出共同依赖。待复验清单同时收录任务和场次，保留来源。
3. 区分分支**待合入**与**落后**。前者是成员分支独有的提交数，后者是集成基线独有的提交数。两者都为零才显示已同步。缺少引用、浅克隆或历史无法比较时保留未知。分支名默认优先取远端跟踪引用，退回本地会标注。
4. “未合入自报”只比较共同祖先至成员分支头之间本人档案的变化，排除已在基线体现的内容。卡片显示分支最新提交，自报行显示该档案最近一次修改的提交。核对编号和证据，分支提交数和自报条数都不能换算为完成率。其他成员的档案改动不作为本人自报。
5. 给出 项目内 `PROGRESS.md` 和 `docs/progress/dashboard.html` 的可点击链接。离线页面可点击 P0 阻塞、待复验或成员卡片，按编号、状态、优先级和证据搜索。页面只反映生成时的快照。

## 维护档案

在 `docs/progress/` 中每人使用一个固定的 JSON 文件。成员、任务、场次的编号应全局唯一。沿用项目已有编号，日期填本次实际更新日，`next_focus` 写下一项可验证的交付。不要根据提交数、文件名或口头百分比代填完成。

```json
{
  "id": "member1",
  "name": "成员 1（关卡）",
  "branch": "feat/levels",
  "updated_at": "2026-12-20",
  "next_focus": "提交入口测距记录给战斗组复验",
  "tasks": [
    {"id": "M1-01", "title": "复测入口到检查点的步数", "status": "in_progress", "priority": "P0"}
  ]
}
```

| 状态 | 记录依据 |
|---|---|
| `todo` | 已排期，尚未开工 |
| `in_progress` | 正在推进，写明下一步 |
| `blocked` | 必填 `blocked_by`，指出依赖方和缺少的交付 |
| `in_review` | 已交付、待集成或复验，尽量附提交号或测试记录 |
| `done` | 通过项目约定的验收，必填 `evidence`，如可复查的提交、测试结果或截图路径 |

解除阻塞后清掉已失效的 `blocked_by`。脚本会检查字段和非空文本，证据内容仍需人工或工具核对。非法状态、损坏的 JSON、缺少证据或重复编号会使校验失败并保留原看板。仅成员分支自报损坏时查看对应卡片的警告，集成统计继续可用。

## 首次接入或调整项目

- 将本技能整个目录放在项目 `.agents/skills/team-progress-cn/`，或使用已安装版本。生成脚本与 `scripts/dashboard.template.html` 必须同目录。推荐统一调用这份脚本，避免维护多套统计代码。
- 仅在需要逐场跟踪时由负责人维护 `docs/progress/story_scenes.json`。顶层为 `{"scenes":[]}`，每项含 `id`、`act`、`name`、`owners`、`status`，支持 `priority`、`evidence`、`blocked_by`。兼容旧场次表用 `note` 记录证据或依赖。
- 可选的 `docs/progress/board.json` 用于固定团队、场次数量及分支。省略时以目录名为标题，使用 origin、develop、main，自动识别同目录下除配置和场次表外的 JSON 为成员档案。设置名单后，缺档或新增未登记成员会报错。团队调整时更新名单，剧本变更时同步场次表和数量。
- 新项目先用 `--check`，再无参数生成工作区预览。提交源档案后按集成基线生成 `PROGRESS.md` 和 `docs/progress/dashboard.html`。成员分支只提交本人档案，不手改生成文件。

```json
{
  "title": "关卡组",
  "base": "develop",
  "release": "main",
  "remote": "origin",
  "members": ["lead.json", "member1.json"],
  "scene_count": 2,
  "scene_priority": "P0"
}
```

示例中的名单和两场验收仅在对应文件齐全时使用。未配置场次默认优先级时，未填写的优先级显示为“—”。

修改生成器后运行 `python -B "<技能目录>/scripts/test_team_progress.py"`。测试使用临时目录及本地 Git 历史。再用实际项目打开离线看板，核对两组统计、筛选、证据搜索和分支变动。
