# 渐进式实战指南模板与脚本清单规范

> **唯一体例**：无论目标代码是“现写”还是“已落盘的开源源码”，**一律按渐进式实战指南（`v0 → v1 → v2 ...`）编写，不写“开源源码导读 / 电梯简介”体例**。

## 写大纲前，按开发过程走一遍

1. 从一个具体功能出发，找到第一个调用它的地方。先说明调用方要得到什么，再决定本节必须写哪些接口和工具。用原版源码核对方法签名、行为和依赖。没有提交记录等证据时，把推演的顺序标明为教学安排。
2. 逐节检查每个依赖第一次被用到时是否已经具备。缺的先补，或把调用推迟。入口分几次接通时，写明后面哪一节会回到哪个文件补哪次调用，并在那一节给出改动。要求原样移植时，先备齐依赖，必要时把相互依赖的文件一起引入，不擅改上游实现。
3. 遮住后面的章节再读一次。读者能从当前需求推出下一步，并在本节结束时指出哪次调用有了什么结果，顺序才成立。

例如，第一版要求倒计时结束就结算，先让关卡启动计时器，到点收到通知。后来允许中途退出再开一局，旧计时器可能让新一局提前结算。这时再让关卡保存计时器编号，退出时取消它。回到游戏里，在旧倒计时结束前重开一局，观察新一局是否被提前结算。

## 一、固定 4 段结构（由 `scripts/build_tutorial.py` 硬编码渲染）

1. **一、进度与目标（15 秒定锚）**
   - 在 `subtitle` 或 `skill_graph` 的当前目标中写清这次谁要做什么、完成后能看到什么，再列文件。
   - 原仓/溯源声明与阅读标记约定（`✍️ 动手写`、`🧪 示例（不用写）`、`diff` 行号说明）
   - 本步文件清单只列前面已完成的依赖和当前要新建、改写的文件。用 `prereq_intro` 说明依赖来自哪一步。
2. **二、前置配套文件（可选，按依赖顺序）**
   - 每个配套文件（接口、特性、数据结构等）独立成节，单节只讲 **1 个概念**：
     `🧪 示例（不用写）` 调用示例或上版的限制 → 原理/对比表 →（跨步复用必带 `🔁 前情回顾`）→ 全 `+` 带行号完整文件 `diff`。
   - 只把 `v0` 就要用的配套文件放在这里。生成器会把它们一起放进首版，后续才需要的依赖随对应需求另开一步。
3. **三、核心文件渐进演进（`v0 → v1 → v2 ...`）**
   - **`v0`** 用 `pain_title`、`pain_code` 展示调用方的目标和预期用法。给出满足这次调用的最小实现、全 `+` 带行号完整文件 `diff` 和可见结果。
   - **`v1 .. vN`（每版只攻克 1 个问题）**：固定顺序——
     1. `🧪 示例（不用写）` 用几行代码展示新需求，指出上版具体缺什么。性能结论要有依据。
     2. （若引用前文类/方法）`🔁 前情回顾`（2～4 行回顾职责与签名）；
     3. 机制讲解：等价展开 / 逐轮运行表 / `✅ vs ❌` 正反例对比 + 何时用/何时不用；
     4. `📍 本版改了哪里`：由脚本按真实 `diff` 自动计算并绑定精确行号；
     5. `✍️ 动手写`：脚本生成的**带行号完整文件 `diff`**（禁止 `...` 省略任何代码行；关键类、方法、核心公式和防坑分支必带中文教学注释，禁止只有英文原注释或裸代码）；
     6. `✅ vN 可见结果` 回到开头那次调用，写清现在能观察到什么。区分预期结果和实测结果。
4. **四、项目实战检验点（以战代考）**
   - 编译与防坑自查清单 + 1 个动手改参数小实验 + 1 个结合本步源码的思考锚点，按[编程带教](mentoring.md)核对。

---

## 二、硬编码脚本用法（`scripts/build_tutorial.py`）

```bash
# 从 JSON 清单生成实战指南（自动跑逐版编译检查 + 生成精确 diff + 行号绑定 + 质量自检）
python -B -X utf8 "<本技能目录>/scripts/build_tutorial.py" spec.json --out Docs/step_1_4_tutorial.md

# 同时输出带 file:/// 可点击链接的副本（适合客户端预览）
python -B -X utf8 "<本技能目录>/scripts/build_tutorial.py" spec.json --out Docs/step_1_4_tutorial.md --artifact /abs/path/step_1_4_tutorial.md

# 单独校验已有教程是否违规（如出现导读结构、diff 省略号、空泛虚词或缺少必填段）
python -B -X utf8 "<本技能目录>/scripts/build_tutorial.py" --lint Docs/step_1_4_tutorial.md
```

### JSON 清单字段速查

```json
{
  "title": "Step 1.4 实战开发指南：关卡倒计时教学示例（`TimerManager`）",
  "subtitle": "先让关卡超时结算，再处理退出重开时的旧回调。",
  "skill_graph_title": "当前工程技能图谱（M1 纯 C# 核心基建）",
  "skill_graph": ["[✅ 已完成] Step 1.1 ...", "[🎯 当前实战] Step 1.4 ..."],
  "source_note": "此处用假设的接口演示排课顺序。移植时按实际源码填写。",
  "prereq_intro": "复用前面已写好的 TimeInfo.cs。实际编写时注明对应步骤。",
  "prereq_files": [
    {"label": "Timer/TimeInfo.cs", "rel_path": "Assets/Game/Scripts/Core/Timer/TimeInfo.cs", "abs_path": "e:/study/Test4/Assets/Game/Scripts/Core/Timer/TimeInfo.cs", "desc": "返回当前 UTC 毫秒时间戳"}
  ],
  "files_to_write": ["新建 `ITimer.cs`", "改写 `TimerManager.cs`（v0 → v4）"],
  "companions": [
    {
      "label": "配套 1：`ITimer.cs` — 标题",
      "target_path": "Assets/Game/Scripts/Core/Timer/ITimer.cs",
      "action": "新建",
      "pain_title": "计时器到点时通知关卡结算",
      "pain_lang": "csharp",
      "pain_code": "// 计时器到点时调用关卡的结算方法\ntimer.OnTimeout += EndRound;",
      "recap": "可选：🔁 前情回顾正文",
      "explanation": "机制讲解与对比表（Markdown）",
      "code": "完整文件源码（或用 code_file 指向本地文件）",
      "post_note": "可选补充提示"
    }
  ],
  "evolution": {
    "heading": "`TimerManager.cs` 渐进演进",
    "target_path": "Assets/Game/Scripts/Core/Timer/TimerManager.cs",
    "intro": "开场提示（例如先清空旧草稿）",
    "v0_action": "覆盖",
    "versions": [
      {
        "tag": "v0",
        "title": "倒计时结束时结算",
        "pain_title": "关卡开始时启动倒计时",
        "pain_lang": "csharp",
        "pain_code": "// 关卡开始时启动 30 秒倒计时\ntimers.Start(30, EndRound);",
        "recap": "可选前情回顾",
        "explanation": "只讲 1 个新概念 + 对比表",
        "code": "v0 完整源码",
        "visible_result": "预期在 30 秒后结算一次。"
      },
      {
        "tag": "v1",
        "title": "退出时取消本局倒计时",
        "pain_title": "重开一局后，旧回调仍会触发结算",
        "pain_lang": "csharp",
        "pain_code": "// 开局时保存编号\nroundTimerId = timers.Start(30, EndRound);\n// 退出时取消旧计时器\ntimers.Cancel(roundTimerId);",
        "recap": "可选前情回顾",
        "explanation": "...",
        "change_notes": [
          {"match": "改动块内唯一子串", "desc": "为什么改、改了什么"}
        ],
        "code": "v1 完整源码",
        "visible_result": "预期开局 10 秒时退出并立即重开。再过 20 秒，新一局仍在进行，直到它自己的 30 秒结束才结算。"
      }
    ]
  },
  "checkpoints_intro": "写完后按下面 3 步自测：",
  "checkpoints": ["1. 编译与防坑自查...", "2. 改参数小实验...", "3. 源码思考锚点..."],
  "next_step_note": "下一步 Step 1.5：...",
  "compile_check": {
    "stage_dir": "/abs/scratch/verify",
    "command": ["dotnet", "csc.dll", "..."]
  }
}
```

- `change_notes` 中每条的 `match` 必须命中对应版本的真实 `diff` 改动块；脚本会自动计算精确行号并校验**所有新增/替换块都被覆盖、无遗漏、无虚标**。
- 可用 `merge_adjacent_lines`（默认 `0`）或单条 `matches: ["子串1", "子串2"]` 把同一方法内的相邻改动块合并为一条改动说明（仍保证 100% 覆盖全部改动块）。
