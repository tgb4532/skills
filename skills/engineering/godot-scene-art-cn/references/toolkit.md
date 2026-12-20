# 离线低模建模与 Godot 预览工具用法

本技能 `scripts/` 目录附带一套零第三方依赖的通用工具（仅需 Python 3.12/3.13 标准库 + Godot 4.x）：

| 文件 | 用途 |
| :--- | :--- |
| `scripts/worldkit.py` | 轻量 Python 3D 低模几何构建库（盒体微倒角、圆柱、梁柱、球体、三角/四边面、分组与盒碰撞），输出 JSON 给 Godot 烘焙 |
| `scripts/bake.gd` | Godot 无头烘焙脚本：将 `worldkit.py` 生成的几何体烘焙为 sRGB 顶点色压缩 `ArrayMesh`（`.res`）与 `.tscn` |
| `scripts/measure.gd` | 递归测量项目中 `.glb` / `.gltf` / `.fbx` / `.tscn` 的真实世界包围盒（含子节点变换与脚底 `min_y`），导出 JSON 方便定标缩放 |
| `scripts/preview.gd` | 固定机位实机取景脚本：支持等距游玩视角、高位全景、`--thumbnail` 快速对照图 |
| `scripts/recipes/example.py` | 最小完整配方样例（双网格路灯 + 基座原点 + 独立碰撞），复制改名即可做新道具或新建筑 |

---

## 一、最小道具配方示例

复制 `scripts/recipes/example.py`，保留 `from worldkit import Mesh, Scene` 与返回 `Scene` 的 `build()`：

```python
from worldkit import Mesh, Scene

def build():
    s = Scene("road_sign", region=False)
    post = Mesh()
    post.box((0, 0.7, 0), (0.18, 1.4, 0.18), "#754027", bevel=0.02)
    post.box((0.2, 1.15, 0), (0.85, 0.30, 0.08), "#D8B98A", bevel=0.02)
    s.mesh("SignPost", post)
    s.solid("SignCol", (0, 0.7, 0), (0.24, 1.4, 0.24))
    return s
```

脚底统一放在 `Y = 0`，正面朝向 `+Z`；若有随机散布，务必固定局部随机种子保证可复现。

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

在目标 Godot 项目根目录运行 `measure.gd` 测量实际包围盒（含 FBX 内部 `100x` 缩放与旋转）：

```powershell
godot --headless --path . --script "<skill-dir>/scripts/measure.gd" -- res://art/packs --json bounds.json
```

- **缩放系数** = `目标高度 / 实测 size.y`
- **脚底贴地偏移** = `-min_y * scale`
- 每次修改场景后，用 `preview.gd` 在**同一机位**复拍对比，确认无穿插、悬空与遮挡再提交。
