# 第 33 篇　Pipes 网格精度退化定位与点云支撑修复

## 对照方法

固定上一轮 1200 和 1600 px 的四份融合点云，每档分别保留一致源视角门槛 1 和 2。保留同一批 11,372,580 个可见参考扫描点、原对齐、500,000 个按面积采样的预测点、种子 43，以及 2、5、10 cm 阈值。基线 PLY 摘要和三档得分必须与上一轮一致。扫描仅供评分。 [上一轮固定点云来源](32-eth3d-pipes-support-fusion-mesh.md)

1. 固定输入点云，分别测试 Poisson 深度 9、10、11，裁剪 0、8、9、10，点插值权重 1、4。各次均用同一份本地 CUDA COLMAP 3.13.0 的 CPU 网格化程序、4 线程。`d9-t10-w1` 是原参数，评分使用上一轮的原始网格。
2. 对网格表面积样本分别量出到融合点云和激光扫描的距离。前者量化曲面离输入证据的距离，后者判断几何偏差。按点云距离分为 0–10、10–20、20–50、50 mm 以上四组，计算每组在激光扫描 20 mm 内的比例。
3. 构建纯点云支撑裁剪候选。面上的三个顶点、三个边中点和质心均参与检查。每个探针的最近点距离除以该最近点在点云中的第八个异点距离，局部尺度上限取全点云的第 90 百分位。只有七个比值均通过门槛的面才保留。该门槛为无量纲比值，算法仅输入三角网格和原融合点云。

Screened Poisson 从带法向的点集估计连续隐函数，并使用稀疏点插值约束。闭合隐曲面在稀疏处可能跨越未采样区域。原裁剪使用密度相关标量，点云支撑裁剪直接检查面片与输入的几何距离。独立激光扫描用于验证两种代理与真实误差之间的关系。 [Screened Poisson 原论文](https://hhoppe.com/proj/screenedpoisson/) · [PoissonRecon 裁剪文档](https://github.com/mkazhdan/PoissonRecon/blob/master/README.md)

## 精度下降发生在哪里

上一轮 1600 px 的两份融合点云在 2 cm 下预测精度分别为 78.26%（门槛 2）和 75.99%（门槛 1）。原参数生成网格后分别降到 43.81% 和 32.97%。进一步按基线网格到融合点的距离划组，2 cm 扫描精度差异明显。

| 1600 px 组 | 距融合点 <10 mm 的表面样本对扫描精度 | 距融合点 ≥50 mm 的表面样本对扫描精度 | 远离融合点样本比例 |
| --- | ---: | ---: | ---: |
| 最少一致源视角 2 | 80.15% | 7.08% | 29.69% |
| 最少一致源视角 1 | 78.12% | 7.63% | 42.42% |

保持相同点云、深度和点权重，关闭原裁剪后，1600 px 的 2 cm 网格精度进一步降到 10.88% 和 3.60%。原裁剪已经去掉了大量精度很低的曲面，基线中仍有离观测支撑较远的表面。同样锁定点云与裁剪参数，Poisson 深度从 9 加到 11 时，门槛 2 的精度从 43.81% 升至 54.64%，完整度却从 24.36% 降到 21.79%。门槛 1 的精度从 32.97% 升到 40.93%，完整度从 28.17% 升到 38.01%。这些结果将误差放大的原因定位在隐曲面拟合及密度裁剪对输入分布的响应，也表明更细的离散层级对不同输入会产生不同取舍。

## 修复效果

1600 px 的覆盖较宽点云（门槛 1）使用 Poisson 深度 11、裁剪 10、点权重 1，再用 1.75 的点云支撑门槛。相对于同一份点云的原网格，2 cm 精度提高 **24.68 个百分点**，完整度提高 **4.79 个百分点**，F-score 提高 **11.56 个百分点**。预测到扫描的 100 mm 封顶均值由 52.73 降到 29.41 mm。扫描到预测的对应均值由 63.52 降到 63.11 mm。该候选的 5 cm 和 10 cm F-score 也提高，完整度分别小幅回落 1.19 和 1.73 个百分点。

| 1600 px，门槛 1 | 2 cm 预测精度 | 2 cm 扫描完整度 | 2 cm F-score | 5 cm F-score | 10 cm F-score |
| --- | ---: | ---: | ---: | ---: | ---: |
| 原网格 | 32.97% | 28.17% | 30.38% | 47.35% | 56.32% |
| 深度 11，未加支撑检查 | 40.93% | 38.01% | 39.42% | 53.04% | 60.57% |
| 深度 11，支撑门槛 1.75 | **57.64%** | **32.96%** | **41.94%** | **54.85%** | **61.57%** |

同一组网格参数和支撑门槛在 1200 px 门槛 1 点云上也改善三项结果。若继续使用原来的门槛 2 点云，深度 11 方案的完整度下降，而深度 9、裁剪 9、点权重 4 配合 2.75 支撑门槛在两档都改善三项指标。

| 固定点云 | 网格配置（深度／裁剪／点权重／支撑门槛） | 2 cm 精度 | 2 cm 完整度 | 2 cm F-score |
| --- | --- | ---: | ---: | ---: |
| 1600 px，门槛 1 | 11／10／1／1.75 | 32.97% → 57.64% | 28.17% → 32.96% | 30.38% → 41.94% |
| 1200 px，门槛 1 | 11／10／1／1.75 | 39.04% → 60.52% | 26.07% → 30.69% | 31.26% → 40.73% |
| 1600 px，门槛 2 | 9／9／4／2.75 | 43.81% → 63.97% | 24.36% → 25.10% | 31.31% → 36.05% |
| 1200 px，门槛 2 | 9／9／4／2.75 | 48.15% → 59.51% | 19.05% → 24.88% | 27.30% → 35.09% |

严格支撑裁剪也会删除贴近真实表面的稀疏三角面。以 1600 px 门槛 2 点云为例，深度 9、裁剪 9、点权重 4 时，支撑 0.75 的网格精度达到 79.14%，完整度降至 10.37%，F-score 为 18.34%。几何候选可出现开放边界，输入点云中已有的位置偏差也可能保留。各参数组合按 Pipes 扫描评分后选出，1200 px 属于同场景复核。当前修复作为可运行的离线候选，项目 Worker 仍按现有默认配置运行。

## 显卡资源与实验范围

前轮记录 RTX 4050 的可用显存为 6141 MiB。1600 px PatchMatch 的整卡显存最高采样值为 636 MiB，原流程完整跑通。GPU 平均利用率 94.34%，表明更快的设备可能缩短估深时间。本轮固定融合点云，后续 Poisson 和支撑裁剪在本机 CPU 上完成。这个配对能够直接检验网格算法对误差的影响，没有比较其它显卡的估深。 [资源采样](28-eth3d-pipes-resolution-ablation.md) · [上轮配对实验](32-eth3d-pipes-support-fusion-mesh.md)

## 复算与产物

第 34 篇在相同 Poisson 输出上进一步对比了方向感知支撑的精度与耗时。 [低开销精度调优](34-eth3d-pipes-fast-mesh-refinement.md)

在 Windows 本地从仓库根目录执行。源点云使用第 32 篇的融合结果，`baseline.ply` 使用同一臂原始 Poisson 网格。其它同场配对的参数和文件摘要记录在归档数据中。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$cloud = "$root/filter-audit/support-comparison-1600/support-1/fused.ply"
$work = "$root/mesh-precision/demo-1600-1"
New-Item -ItemType Directory -Force $work | Out-Null
& "$root/tools/bin/colmap.exe" poisson_mesher --input_path $cloud `
  --output_path "$work/d11-t10-w1.ply" --PoissonMeshing.depth 11 `
  --PoissonMeshing.trim 10 --PoissonMeshing.point_weight 1 --PoissonMeshing.num_threads 4
& .\data\local-frontend\.venv\Scripts\python.exe -X utf8 scripts/point_supported_mesh.py `
  --cloud $cloud --mesh "$work/d11-t10-w1.ply" --radius-factor 1.75 `
  --output "$work/precision-candidate.ply"
```

评分使用 `scripts/evaluate_eth3d_mesh_precision.py`。扫描、参考深度、相机和对齐参数沿用第 32 篇的命令，`--paired-evidence` 指向第 32 篇归档，`--arm` 采用 `分辨率-门槛=候选目录`。候选目录包含 `fused.ply`、`baseline.ply` 和参数对照网格。用 `--poisson-variant d11-t10-w1 --filter-base d11-t10-w1 --radius-factor 1.75` 复算主要修复。 [复算程序](../../scripts/evaluate_eth3d_mesh_precision.py) · [支撑检查程序](../../scripts/point_supported_mesh.py) · [完整实验数据](../geometry-evaluation-evidence/eth3d-pipes-4050-mesh-precision.json)

本地可查看的 1600 px 修复网格位于 `data/eth3d-pipes-4050/mesh-precision/1600-1/precision-candidate.ply`。用独立命令重新生成，文件摘要与已评分的网格一致。后端 `python -X utf8 -m pytest -q --disable-warnings` 通过 222 项。新增合成例验证跨越无点区域的三角面被剔除、已支撑的面保留，模型整体放大时判定一致。前端 `npm --prefix frontend run build` 通过。 [回归测试](../../backend/tests/test_point_supported_mesh.py)
