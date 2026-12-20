# 提验、复验与发布

## 按需查询

| 场景 | 做法 |
| --- | --- |
| 已约定每天首次开工 | `python -B -X utf8 tools/review_requests.py --start-day --json`。沿用本机日历。首次刷新登记的远端引用，不合并、不切分支。当天再调用返回空数组。同步或检查失败时保留重试机会 |
| 主动询问所有待验 | 按项目配置刷新远端引用，已刷新则复用，运行 `python -B -X utf8 tools/review_requests.py --integrated` 看全部有效申请。只给出申请版本，后续普通推送不能替代它 |
| 只查尚未告知的申请 | 已同步引用后用 `python -B -X utf8 tools/review_requests.py --new --json`。只读，无需重复联网 |
| 已在对话中实际告知 | `python -B -X utf8 tools/review_requests.py --ack <完整提交号>`，多项用空格分隔。只登记本次确实说过的版本。该操作不等于通过、退回或合入 |
| 负责人看进度 | 本次需要最新数据且尚未同步时先刷新一次远端。有排期用 `python -B -X utf8 tools/review_requests.py --integrated --brief` 看文字。只在核对阶段、剩余任务等明细时加 `--json` |
| 复核提验或合入 | `python -B -X utf8 tools/review_requests.py --integrated --json` 查 `changes`、`approved`、`review_issues` 等。可用 `--base-ref develop` 核对本地集成提交，或传历史提交号 |
| 成员更新本人档案 | `python -B -X utf8 tools/review_requests.py --check`。未加 `--integrated` 时校验工作区文件 |

**提醒**　需要人工试玩时，先告诉负责人可以验什么。负责人主动询问时据实回答。同步失败不能声称没有提验。

**隐私与去重**　日期和已告知版本留在当前克隆公用 Git 目录的 `team-progress-cn/notifications/`，不进工作树。不同工作树和客户端共用记录。同一编号新提交可以再次提醒。未通知成功时用 `--new` 重查。不要批量标记无关申请。

**困难与延期**　约定的 `--alerts` 只提示尚未报告的困难或已过交付周的事项。输出后本机保存当前清单，下次不重复。该操作不发起提验、不代发消息。

## 主动提验模式

仅 `docs/progress/reviews.json` 配置了 `review_queue` 的项目使用本节。负责人负责验收结论，成员交付和正式集成各有自己的状态。反馈沿用项目原沟通渠道。用户明确退回或通过时，先定位本人、任务号和实测版本。多版有歧义时先确认，按实际裁定范围更新。开工仅提醒新提验和约定的新增困难与延期。不要擅自发消息、删远端分支、覆盖成员代码或另建回执面板。

1. **日常开发**　允许在个人分支提交和推送半成品。启用 `review_config` 后，日常检查一直核对权限、档案身份、临时引用并拦截自行标完成。可玩场景和完整覆盖留到正式提验与合入时检查。进度档案改动、提交次数、截图和自报完成都不触发提验。主动提验只读远端跟踪分支。
2. **申请验收**　交付就绪时，成员在本人档案把这项任务设为 `in_review`，`evidence` 写入口、操作、预期和复位方式。按项目规则完成检查，提交标题仅写 `提验 任务编号`，例如 `git commit -m "提验 M3-09"`。一笔只提一项，推到本人分支。待测实现和档案必须已经在该提交中。对已推送的完整交付，也可在检查后用 `git commit --allow-empty -m "提验 M3-09"` 明确点名。同步主干的合并提交不算提验。
3. **筛选**　负责人复用已刷新引用，执行 `python -B tools/review_requests.py --integrated --json`。`changes` 只列主动申请中的最新提验版本，`review_issues` 说明未入队原因。`check_submissions` 为 true 时，按提验提交运行本技能的 `team_guard.py check`，用可信集成工作树的 `tools/team_policy.json` 检查。检查失败仅给出整改原因，禁止当成通过。验收从 `commit` 指定的版本启动，不能直接用后续分支头替代。
4. **未通过**　仅在负责人明确退回时，在 `review_queue.returned` 追加一条记录，含 `member`（成员 ID）、`head`（本次退回的完整提交号）和 `tasks`（仅被退回的任务编号数组）。一项多次退回时用最后一次。普通推送不恢复，按原编号用更新的提交重提。历史断裂时核查版本，不静默放行或清空其他任务。
5. **复验通过**　负责人明确确认后，在 `review_queue.approved` 追加 `member`、`task`（单个任务编号）、`head`（实测提验的完整提交号）、`verification`（实测步骤和通过依据）。`approved` 只认该版本，通过待合入单列。同一任务新版要重新验。合入前核对实际范围、保留发布门禁和授权，防止夹带同分支其他未通过任务。集成后，已提交的批准记录、已合入的提验提交和该任务的档案内容一致时，集成查询才按 `done` 计入，无需成员手改。验收结论本身不授权推送和清理。

负责人可在 `reviews.json` 加入 `"review_queue": {"check_submissions": true, "returned": [], "approved": []}` 启用。配合本技能的检查器时，在 `tools/team_policy.json` 顶层加 `"review_config": "docs/progress/reviews.json"`，在可信集成分支更新本机钩子。合入前先提交审批记录，运行 `check --approved --branch <成员分支> --target <集成分支> --base <集成提交> --head <实测提交>`。根据授权以 `--no-ff` 合入该提交。合并改了实测内容须重提。发布只接收从已测集成版本向稳定分支的完整合并。未接入提交检查的项目省略 `check_submissions`。默认 `--integrated` 在集成分支可预览本机的提验筛选，统计与个人档案仍读集成提交。显式 `--base-ref` 一律使用指定提交的配置。配置先提交再按已提交基线刷新发布。没有配置主动提验的项目只提供档案校验与查询，不将自报转为提验。

### 已解除的历史阻塞

成员档案仍写着等待接入时，先核对真实修复。负责人可在 `review_queue.resolved_blockers` 按项记录 `member`、`task`、`head`（实际解除依赖的完整集成提交号）及 `next_step`（现在能独立做的复验）。集成查询只在修复已进入所选基线、任务仍与该提交中的原记录一致时排除该阻塞，并显示「已解阻，待更新」。保留原档案和验收数。新阻塞必须重新核对。

## 日常集成与正式发布

先核对项目配置中的 `base`、`release`、成员分支和远端。采用双主干的项目，成员从最新集成分支同步到本人功能分支，日常只推本人分支。负责人日常集成只更新 `base`（如 `develop`）。仅在里程碑验收通过并明确获准发版后更新 `release`（如 `main`）和标签。多仓库分别核对目标，单独维护技能的仓库沿用自己的发布分支。
