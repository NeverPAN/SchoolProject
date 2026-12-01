# 第 28 篇　Pipes 稠密分辨率 1200 与 1600 px 单因素对照

## 实验设计

2026 年 11 月 30 日在本地 RTX 4050 Laptop GPU 上进行。1200 px 组使用第 26 篇已有产物及阶段日志。1600 px 组复用同一组 14 张 ETH3D Pipes 输入照片和 1200 px 跑次的稀疏模型，单独重跑去畸变、PatchMatch、融合和 Poisson。比较使用同一份激光扫描、同一相机对齐矩阵和第 27 篇的多视角可见定义。 [1200 px 基线](26-eth3d-pipes-4050.md) · [可见区域核查](27-eth3d-pipes-visible-coverage.md)

| 控制项 | 本次口径 |
| --- | --- |
| 照片与稀疏模型 | 14 张原输入的 SHA-256 逐一与 1200 px 基线匹配。1600 px 直接读取原 `run-1200/sparse/0`，稀疏二进制哈希前后相同。 |
| 计算设备和引擎 | 同一 RTX 4050、GPU 索引 0、同一 SHA-256 的官方 Windows CUDA COLMAP 3.13.0。 |
| 唯一实验参数 | 稠密长边 1200 → 1600 px，分别通过去畸变、PatchMatch 和融合三处尺寸参数传递，三个阶段使用一致的分辨率。 |
| 保持相同的参数 | PatchMatch 5 次迭代及几何一致性，融合至少 3 个支持像素，Poisson depth 9、trim 10、4 线程。输出使用独立目录。 |
| 计时和显存 | 两组比较同样四个阶段之和以及独立的 PatchMatch 时间。按约 2 s 间隔取 PatchMatch 期间整卡显存最高采样值与 GPU 利用率。 |

## 共同可见区评分

固定参考 $G_v$ 是第 27 篇按官方深度核实的 **11,372,580 个至少两张输入照片支持可见的扫描点**。可见性判据为 3×3 像素邻域及 2 cm 轴向深度容差。点云使用全部点，网格均按表面积采样 500,000 点，种子为 43，复用原模型到扫描坐标变换。几何容差为 2、5 和 10 cm。

可见区的精度和 F-score 还需要规定预测分母。对于每个预测样本，在最多 10 cm 内查询全扫描最近点。仅排除能关联到可见区外参考点的预测样本。10 cm 内没有任何扫描支持的预测样本仍计在分母，并在三档容差下均计为不准确。保留的预测集记为 $P_v$。用 $P_v\to G_v$ 计算精度，用 $G_v\to P_v$ 计算完整度，F-score 取二者的调和平均。第 27 篇从可见参考点到全预测集计算完整度，本篇裁选了两个方向，因而也同时保存全扫描分数，供与原基线核对。此分组由固定参考和同一关联规则定义。

## 质量实测

| 容差 | 产物 | 精度 1200 → 1600 | 完整度 1200 → 1600 | F-score 1200 → 1600 |
| --- | --- | ---: | ---: | ---: |
| 2 cm | 融合点云 | 74.61% → 78.22% | 22.20% → 23.66% | 34.22% → 36.33% |
| 2 cm | Poisson 网格 | 48.05% → 46.96% | 18.91% → 21.40% | 27.14% → 29.40% |
| 5 cm | 融合点云 | 88.53% → 88.99% | 33.14% → 33.65% | 48.23% → 48.84% |
| 5 cm | Poisson 网格 | 67.47% → 64.55% | 23.15% → 25.44% | 34.47% → 36.50% |
| 10 cm | 融合点云 | 93.76% → 93.63% | 40.23% → 40.61% | 56.31% → 56.64% |
| 10 cm | Poisson 网格 | 86.38% → 83.31% | 25.82% → 28.17% | 39.76% → 42.10% |

- **点云**。融合点数从 281,341 增至 457,310（约 +62.5%）。2 cm 下，达到容差的共同可见参考点由 2,525,158 增至 2,690,765，增加 **165,607 个**，完整度提高 **1.46 个百分点**。5 和 10 cm 完整度分别提高约 0.51 和 0.37 个百分点。加密带来的点数增长显著大于可见范围覆盖增长。
- **网格**。三角面数从 39,998 增至 53,839。三个阈值下完整度和 F-score 都升高，精度均下降。2 cm 下完整度增加 **2.49 个百分点**，精度下降约 **1.09 个百分点**，体现扩展覆盖带来的质量取舍。可见区裁掉的网格采样点为 1,017 和 1,463，剩余预测分母分别是 498,983 和 498,537。 [共同可见区计数及全扫描复核](../geometry-evaluation-evidence/eth3d-pipes-4050-resolution-visibility.json)

## 耗时与资源实测

| 指标 | 1200 px | 1600 px |
| --- | ---: | ---: |
| 实际去畸变图像尺寸 | 1200 × 799 | 1600 × 1065 |
| 去畸变 | 2.59 s | 2.29 s |
| PatchMatch | 205.68 s | 286.13 s |
| 融合 | 3.32 s | 5.87 s |
| Poisson | 2.29 s | 2.82 s |
| 四阶段合计 | 213.88 s | 297.11 s |
| PatchMatch 期间整卡显存最高采样值 | 436 MiB | 636 MiB |
| PatchMatch 的 GPU 平均利用率 | 95.47% | 94.34% |
| PatchMatch 的 GPU 采样次数 | 101 | 139 |

四阶段合计增加 **83.23 s（38.92%）**，大部分增量来自 PatchMatch。显存最高采样值增加 **200 MiB**，1600 px 测得使用约 6141 MiB 物理显存的 10.36%。两组各只有一次跑次。计时均排除稀疏重建、下载、评分和发布。显存统计由约 2 s 间隔的整卡采样汇总。 [阶段参数、时长和逐次 GPU 采样](../geometry-evaluation-evidence/eth3d-pipes-4050-resolution-run.json)

## 判读

在这组照片和同一稀疏模型上，1600 px 带来了可见区的几何收益，幅度小于计算成本的增长。点云在严格的 2 cm 下提升最明显，覆盖不足依然存在。网格的 F-score 上升，同时其精度下降，后续比较网格参数时应继续分别报告三项分数。单场景各一次的结果适合指导下一组对照。本轮保留原默认设置。1600 px 已在本地完成，仍有显存余量。集群是否有质量收益需与更高分辨率或不同视图配置的实测配对判断，本轮未连接集群。

## 复现

本地原图、CUDA 工具、运行日志、点云、网格和计时脚本均保存在 F 盘的 `data/eth3d-pipes-4050/` 下。重跑 1600 px 时读取原 `run-1200/sparse/0`，输出到新的目录。各阶段实际命令见[运行数据](../geometry-evaluation-evidence/eth3d-pipes-4050-resolution-run.json)。使用以下命令复核共同可见区评分。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$env:OPENBLAS_NUM_THREADS = '1'
$old = "$root/run-1200"
$new = "$root/run-1600"
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval"
$inputCameras = "$root/inputs/pipes_dslr_undistorted/pipes/dslr_calibration_undistorted"
$depthCameras = "$root/inputs/pipes_dslr_jpg/pipes/dslr_calibration_jpg"
$depth = "$root/inputs/pipes_dslr_depth/pipes/ground_truth_depth"
$py = '.\data\local-frontend\.venv\Scripts\python.exe'
& $py -X utf8 scripts/evaluate_eth3d_visibility.py --reference "$scan/scan1.ply" `
    --scan-pose "$scan/scan_alignment.mlp" --input-cameras $inputCameras `
    --depth-cameras $depthCameras --depth-dir $depth --run-manifest "$old/run.json" `
    --alignment "$old/alignment.json" --prediction "fused1200=$old/fused.ply" `
    --prediction "fused1600=$new/fused.ply" --prediction "poisson1200=$old/mesh.ply" `
    --prediction "poisson1600=$new/mesh.ply" --depth-tolerance 0.02 `
    --threshold 0.02 --threshold 0.05 --threshold 0.10 --samples 500000 --seed 42 `
    --visible-score --output "$new/paired-visibility-recheck.json"
```

核对了两组实际命令仅有分辨率参数及输出路径差异，1200 px 封存模型的全扫描阈值计数和分数保持一致。后端 `python -X utf8 -m pytest -q --disable-warnings` 共 **213 项通过**。新增用例验证可见区 F-score 的双向分母和无参考支持的预测样本处理。
