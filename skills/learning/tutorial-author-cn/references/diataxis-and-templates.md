# 渐进式实战指南模板与脚本清单规范

> **唯一体例**：无论目标代码是“现写”还是“已落盘的开源源码”，**一律按渐进式实战指南（`v0 → v1 → v2 ...`）编写，不写“开源源码导读 / 电梯简介”体例**。

## 一、固定 4 段结构（由 `scripts/build_tutorial.py` 硬编码渲染）

1. **一、进度与目标（15 秒定锚）**
   - 当前工程技能图谱（标注已完成 / 当前目标 / 下一步）
   - 原仓/溯源声明与阅读标记约定（`✍️ 动手写`、`🧪 示例（不用写）`、`diff` 行号说明）
   - 本步文件清单（已铺好工具表 + 本步新建/改写文件列表）
2. **二、前置配套文件（可选，短文件优先）**
   - 每个配套文件（接口、特性、数据结构等）独立成节，单节只讲 **1 个概念**：
     `🧪 示例（不用写）` 5 行痛点 → 原理/对比表 →（跨步复用必带 `🔁 前情回顾`）→ 全 `+` 带行号完整文件 `diff`。
3. **三、核心文件渐进演进（`v0 → v1 → v2 ...`）**
   - **`v0`（最简可编译骨架）**：只留最小骨架与 1 个概念，全 `+` 带行号完整文件 `diff` + 可见结果。
   - **`v1 .. vN`（每版只攻克 1 个问题）**：固定顺序——
     1. `🧪 示例（不用写）`：5 行旧写法暴露**具体崩点/性能后果**（禁止空泛词：`更优雅 / 更专业 / 更规范 / 最佳实践`）；
     2. （若引用前文类/方法）`🔁 前情回顾`（2～4 行回顾职责与签名）；
     3. 机制讲解：等价展开 / 逐轮运行表 / `✅ vs ❌` 正反例对比 + 何时用/何时不用；
     4. `📍 本版改了哪里`：由脚本按真实 `diff` 自动计算并绑定精确行号；
     5. `✍️ 动手写`：脚本生成的**带行号完整文件 `diff`**（禁止 `...` 省略任何代码行；关键类、方法、核心公式和防坑分支必带中文教学注释，禁止只有英文原注释或裸代码）；
     6. `✅ vN 可见结果`：具体编译或运行结果。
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
  "title": "Step 1.4 实战开发指南：原版 TaoTie 定时器系统（`TimerManager`）",
  "subtitle": "对应原仓：...（v0 → v4 全部通过编译零警告验证）",
  "skill_graph_title": "当前工程技能图谱（M1 纯 C# 核心基建）",
  "skill_graph": ["[✅ 已完成] Step 1.1 ...", "[🎯 当前实战] Step 1.4 ..."],
  "source_note": "原仓 1:1 溯源声明正文",
  "prereq_files": [
    {"label": "Timer/TimeInfo.cs", "rel_path": "Assets/Game/Scripts/Core/Timer/TimeInfo.cs", "abs_path": "e:/study/Test4/Assets/Game/Scripts/Core/Timer/TimeInfo.cs", "desc": "返回当前 UTC 毫秒时间戳"}
  ],
  "files_to_write": ["新建 `ITimer.cs`", "改写 `TimerManager.cs`（v0 → v4）"],
  "companions": [
    {
      "label": "配套 1：`ITimer.cs` — 标题",
      "target_path": "Assets/Game/Scripts/Core/Timer/ITimer.cs",
      "action": "新建",
      "pain_title": "直接传 Action 闭包的 2 个真实坑",
      "pain_lang": "csharp",
      "pain_code": "// 5 行真实报错/GC 示例",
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
        "title": "最简骨架 — ...",
        "pain_title": "5 行旧写法真实问题",
        "pain_lang": "csharp",
        "pain_code": "...",
        "recap": "可选前情回顾",
        "explanation": "只讲 1 个新概念 + 对比表",
        "code": "v0 完整源码",
        "visible_result": "保存回 Unity，Console 0 Error、0 Warning"
      },
      {
        "tag": "v1",
        "title": "...",
        "pain_title": "...",
        "pain_lang": "csharp",
        "pain_code": "...",
        "recap": "可选前情回顾",
        "explanation": "...",
        "change_notes": [
          {"match": "改动块内唯一子串", "desc": "为什么改、改了什么"}
        ],
        "code": "v1 完整源码",
        "visible_result": "..."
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
