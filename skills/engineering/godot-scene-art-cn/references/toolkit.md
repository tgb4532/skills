# 离线低模建模与 Godot 预览工具用法

使用 Python 3.12/3.13 标准库与 Godot 4.7.2。以下命令在技能根目录运行。先设置环境变量 `GODOT_BIN`，或把第一行的 `$env:GODOT_BIN` 换成带引号的 Godot 可执行文件绝对路径。

| 文件 | 用途 |
| :--- | :--- |
| `scripts/worldkit.py` | Python 低模几何、顶点色、场景节点分组与碰撞 |
| `scripts/bake.py` | 调用配方的 `build()`，写出二进制 `meshes.bin`，调用 Godot 烘焙网格并生成 `.tscn` |
| `scripts/bake.gd` | 在临时项目中读取 `meshes.bin`，生成带 sRGB 顶点色的压缩 `ArrayMesh`（`.res`） |
| `scripts/measure.gd` | 递归测量项目中 `.glb` / `.gltf` / `.fbx` / `.tscn` 的真实世界包围盒（含子节点变换与脚底 `min_y`），导出 JSON 方便定标缩放 |
| `scripts/preview.gd` | 用正交相机预览场景或网格，使用 Godot 的 `--resolution` 调整输出尺寸 |
| `scripts/recipes/example.py` | 最小完整配方样例（双网格路灯 + 基座原点 + 独立碰撞），复制改名即可做新道具或新建筑 |

---

## 一、最小道具配方示例

先试跑内置路灯。只运行可信 Python 配方，目标目录必须是现有项目之外的新目录。预览需要图形桌面。

```powershell
$godot = $env:GODOT_BIN
$run = Join-Path ([IO.Path]::GetTempPath()) ("godot-art-" + [guid]::NewGuid().ToString("N"))
python -B scripts/bake.py scripts/recipes/example.py $run --godot $godot
if ($LASTEXITCODE -ne 0) { throw "烘焙失败" }
& $godot --headless --path $run --script (Resolve-Path scripts/measure.gd).Path -- "$run/bounds.json" res://art/prefabs
if ($LASTEXITCODE -ne 0) { throw "测量失败" }
& $godot --path $run --resolution 768x432 --script (Resolve-Path scripts/preview.gd).Path -- res://art/prefabs/waylamp.tscn "$run/lamp.png" 0 0 3.4 22 35 0 0.63
if ($LASTEXITCODE -ne 0) { throw "预览失败" }
```

核对 `lamp.png` 和 `bounds.json`。路灯由两份网格组成，总高约 2.251 米。确认后按原相对路径复制 `art/prefabs/waylamp.tscn` 和 `art/prefabs/waylamp/` 中的网格。临时工程与 `meshes.bin` 留在原处。

预览脚本的 `--` 后依次填写资源路径、PNG 绝对路径、焦点 X/Z、正交高度、俯角、偏航角、参照模型、可选脚底 Y。镜头焦点 Y 为脚底 Y 加 0.495 米。参照模型用 `0` 关闭，或填 `res://` 下的模型路径。`1` 沿用旧项目的 `art/prefabs/hero_debugger.tscn`。预览优先借用旧项目主世界光照。没有该主世界时，独立场景沿用自带灯光或环境，裸模型自动使用临时补光。验收游戏内光照请再看正式相机。

复制 `scripts/recipes/example.py`，保留 `from worldkit import Mesh, Scene` 与返回 `Scene` 的 `build()`：

```python
from worldkit import Mesh, Scene

def build():
    s = Scene("road_sign", directory="art/prefabs", region=False)
    post = Mesh()
    post.box((0, 0.7, 0), (0.18, 1.4, 0.18), "#754027", bevel=0.02)
    post.box((0.2, 1.15, 0), (0.85, 0.30, 0.08), "#D8B98A", bevel=0.02)
    s.mesh("SignPost", post)
    s.solid("SignCol", (0, 0.7, 0), (0.24, 1.4, 0.24))
    return s
```

独立道具使用 `region=False`，避免引用原项目的区域脚本。外部资源需另外按原路径放入临时项目。脚底统一放在 `Y = 0`，正面朝向 `+Z`。随机散布时固定局部随机种子以便复现。

---

## 二、`worldkit.py` 常用几何接口速查

右手坐标系、单位米、`Y` 向上、角度用度（`yaw = 90` 将 `+Z` 转向 `+X`），颜色传 `"#RRGGBB"`：

| 调用 | 参数说明 |
| :--- | :--- |
| `m.box(pos, size, color, bevel=0, yaw=0, rx=0, rz=0)` | 中心点、三轴尺寸；倒角小于最短边一半 |
| `m.cyl(pos, r, h, color, n=12, top=None)` | 底半径、高、边数、顶半径（适合塔顶、柱础） |
| `m.beam(a, b, r, color, n=8, top=None)` | 两端点间的立柱、斜梁、树干枝杈 |
| `m.ball(pos, r, color, n=10, rings=6)` | 半径支持三元组做椭球（灌木、灯罩、果子） |
| `m.tri(a, b, c, color)` / `m.quad(a, b, c, d, color)` | 右手定则外法线，支持逐顶点颜色 |
| `s.group(name, pos)` / `s.mesh(name, m, pos)` / `s.asset(name, "res://…", pos)` | 返回节点路径，传给 `parent=` 实现整组移动 |
| `s.solid(name, pos, size, parent=...)` | 简化静态盒碰撞；设 `rx`/`rz` 可作平滑坡面碰撞 |

---

## 三、资产测量与定标（导入外部 `.glb`/`.fbx` 必做）

将 `$project` 设为已导入资源的 Godot 项目副本目录，替换资产目录并沿用上面的 `$run`。输出路径在前，可接多个 `res://` 目录。

```powershell
& $godot --headless --path $project --script (Resolve-Path scripts/measure.gd).Path -- "$run/assets.json" res://art/packs
```

- JSON 以资源路径为键，值按 `[min_x, min_y, min_z, size_x, size_y, size_z]` 排列。
- **缩放系数** = `目标高度 / 实测 size_y`
- **脚底贴地偏移** = `-min_y * scale`
- 每次修改场景后，用 `preview.gd` 在**同一机位**复拍对比，确认无穿插、悬空与遮挡再提交。
