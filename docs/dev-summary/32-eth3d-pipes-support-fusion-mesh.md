# 第 32 篇　Pipes 一致源视角门槛的融合与网格对照

## 实验设计

第 31 篇在同一次几何估深上发现，将末端最少一致源视角从 2 降为 1 可恢复最多可见扫描点。本轮先验证 1600 px，再用 1200 px 复核。两档分别复用原跑次的 14 张去畸变照片、相机模型、光度深度和法向初始化，在 RTX 4050 上只重跑几何估深。两个门槛的产物都从各自分辨率下同一次末次扫描的候选生成。 [逐规则诊断](31-eth3d-pipes-patchmatch-filter-rules.md)

1. 诊断程序记录候选深度、候选法向和每个源视角的失败标记。法向与深度按 COLMAP 的最终方向导出。
2. 门槛 2 使用 COLMAP 实际输出。逐像素确认记录能复现保留或清零后的深度与法向。门槛 1 仅把恰有一个通过全部规则的源视角所支持的候选深度和法向加回，其他像素保持一致。
3. 每档两臂使用同一份 Windows COLMAP 3.13.0 运行融合和 Poisson。融合最少像素数 3，长边与该档相同，使用单线程以固定遍历。Poisson 深度 9、裁剪 10、4 线程，与既有 Pipes 设置一致。原第 28 篇的融合使用自动线程，因此本文的门槛对比基于新跑次。
4. 评分固定为已有的 **11,372,580 个至少两视角可见的扫描点**，使用原对齐与预测范围规则。深度反投影及点云使用全部有效样本，网格按面积采样 500,000 点且种子为 43。比较 2、5、10 cm 下的预测精度、扫描完整度与 F-score。双向平均距离在 100 mm 封顶。 [范围协议](29-eth3d-pipes-stage-coverage.md) · [已发表的分辨率对照](28-eth3d-pipes-resolution-ablation.md)

## 1600 px 主实验

| 阶段 | 2 cm 精度 | 2 cm 完整度 | 2 cm F-score |
| --- | ---: | ---: | ---: |
| 几何深度 | 72.15% → 60.58% | 33.47% → 50.04% | 45.72% → 54.81% |
| 融合点云 | 78.26% → 75.99% | 23.68% → 31.39% | 36.35% → 44.43% |
| Poisson 网格 | 43.81% → 32.97% | 24.36% → 28.17% | 31.31% → 30.38% |

各列均从门槛 2 指向门槛 1。融合后的精度差缩小到 2.27 个百分点，F-score 提升 8.07 个百分点。Poisson 网格的覆盖仍提高 3.81 个百分点，但精度下降 10.84 个百分点，2 cm F-score 净降 0.93 个百分点。容差放宽后，网格 F-score 在 5 cm 增加 6.68 个百分点，在 10 cm 增加 8.92 个百分点。

2 cm 下，放宽门槛在深度阶段新增 1,884,523 个原门槛未命中的扫描点。其中 405,555 个也是融合阶段相对原门槛的新增命中（21.52%），453,431 个也是网格阶段的新增命中（24.06%）。两个比例均以深度新增命中为分母。Poisson 网格总体新增 1,189,765 个命中，同时丢掉原网格命中的 756,032 个点，净增 433,733 个。跨阶段只比较扫描点命中，连续表面可通过插值在别处形成命中。

## 1200 px 复核

| 阶段 | 2 cm 精度 | 2 cm 完整度 | 2 cm F-score |
| --- | ---: | ---: | ---: |
| 几何深度 | 68.06% → 57.01% | 33.17% → 49.61% | 44.60% → 53.06% |
| 融合点云 | 74.72% → 72.77% | 22.20% → 28.53% | 34.23% → 40.99% |
| Poisson 网格 | 48.15% → 39.04% | 19.05% → 26.07% | 27.30% → 31.26% |

1200 px 的融合点云也得到覆盖提升，精度下降 1.95 个百分点。该分辨率下网格的 2 cm 完整度提高 7.02 个百分点，足以抵消 9.11 个百分点的精度下降对 F-score 的影响，F-score 提高 3.96 个百分点。表中百分数和百分点均按未四舍五入的原值计算。

深度阶段新增 1,870,047 个扫描点，其中 289,933 个也是融合阶段相对原门槛的新增命中（15.50%），316,285 个也是网格阶段的新增命中（16.91%）。Poisson 网格总体新增 1,358,160 个命中，丢掉原网格命中的 559,875 个点，净增 798,285 个。

## 容差与几何误差

| 长边 | 网格容差 | 精度 2→1 | 完整度 2→1 | F-score 2→1 |
| ---: | ---: | ---: | ---: | ---: |
| 1600 px | 5 cm | 61.69% → 53.29% | 30.33% → 42.59% | 40.66% → 47.35% |
| 1600 px | 10 cm | 80.11% → 67.77% | 33.66% → 48.18% | 47.40% → 56.32% |
| 1200 px | 5 cm | 67.42% → 56.39% | 23.21% → 37.96% | 34.54% → 45.38% |
| 1200 px | 10 cm | 86.35% → 71.74% | 25.84% → 42.86% | 39.78% → 53.66% |

| 长边 | 阶段 | 预测 → 扫描封顶均值（mm） | 扫描 → 预测封顶均值（mm） |
| ---: | --- | ---: | ---: |
| 1600 px | 几何深度 | 21.21 → 31.37 | 61.24 → 37.04 |
| 1600 px | 融合点云 | 18.03 → 19.49 | 69.74 → 59.49 |
| 1600 px | Poisson 网格 | 42.94 → 52.73 | 72.87 → 63.52 |
| 1200 px | 几何深度 | 23.33 → 33.33 | 61.19 → 37.33 |
| 1200 px | 融合点云 | 19.36 → 20.69 | 70.45 → 61.24 |
| 1200 px | Poisson 网格 | 37.58 → 48.95 | 79.00 → 67.14 |

在两档分辨率中，放宽门槛均让固定扫描点更接近预测表面，同时使预测表面平均偏离扫描更远。融合把 2 cm 精度的代价控制在约 2 个百分点。固定参数的 Poisson 阶段将该代价扩大到约 9 至 11 个百分点。1600 px 的融合点从 462,082 增至 556,114，网格面数从 40,679 降至 21,401。1200 px 的融合点从 285,041 增至 335,065，网格面数从 40,399 降至 17,490。面数变化反映两臂表面的不同，点数和面数均需与几何距离共同解读。 [三档完整评分、双向误差和逐点计数](../geometry-evaluation-evidence/eth3d-pipes-4050-support-fusion-mesh.json)

## 判断与核验

第 33 篇固定本实验的点云做了网格参数对照，并生成了点云支撑修复候选。 [网格精度定位与修复](33-eth3d-pipes-mesh-precision.md)

在当前 Pipes 配置下，门槛 1 改善了两组融合点云的完整度和 F-score。最终网格在 5 cm 和 10 cm 容差下均改善 F-score，在 2 cm 下随分辨率出现相反变化。若项目将 2 cm 网格质量作为验收重点，现有证据不足以把默认门槛降为 1。实验覆盖一个场景、各一组运行和固定的 Poisson 深度及裁剪值。要区分 Poisson 拟合与裁剪各自的影响，需要固定点云另做网格参数对照。

两档各 49 份源文件与原输入的摘要一致。28 组捕获的深度与拒绝标记、两种门槛的深度评分，均与第 31 篇完全一致，并逐像素核对了两套深度和法向、四组 PLY 的摘要及各阈值下的覆盖差集。后端运行 `python -X utf8 -m pytest -q --disable-warnings`，221 项通过。前端运行 `npm --prefix frontend run build`，构建通过。捕获、PLY、日志和工具均在 F 盘，集群未参与。 [测试代码](../../backend/tests/test_eth3d_support_pair.py)

## 复算

在第 31 篇的本地诊断源码中用 `git apply --unidiff-zero` 追加法向捕获补丁，再用相同构建选项编译 `pipes_patchmatch_audit`。新补丁保留第 31 篇的深度和逐源视角拒绝标记逻辑。以独立捕获目录按 1600、1200 px 顺序运行 GPU 程序，并将原 `dense/stereo/fusion.cfg` 一并复制。每个目录应包含 14 份筛选前深度、候选法向、拒绝标记、源视角清单，以及正常几何深度和法向。按 `sha256sum "$BUILD/src/colmap/mvs/pipes_patchmatch_audit" > "$AUDIT/paired-binary.sha256"` 保存构建指纹，`$AUDIT` 为两档捕获目录的共同父目录。确认每档文件齐全后创建 `capture-complete` 标记。 [构建与原始输入清单](31-eth3d-pipes-patchmatch-filter-rules.md#复算与文件位置) · [法向捕获补丁](../../scripts/patches/colmap-3.13-pipes-filter-normal-capture.patch)

在仓库根目录执行，`--output` 提供新的结果目录。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$env:OPENBLAS_NUM_THREADS = '1'
$python = '.\data\local-frontend\.venv\Scripts\python.exe'
$audit = "$root/filter-audit"
foreach ($edge in 1600, 1200) {
    & $python -X utf8 scripts/run_eth3d_support_pair.py --edge $edge `
        --capture "$audit/paired-$edge" --cameras "$root/run-$edge/dense-camera-txt" `
        --colmap "$root/tools/bin/colmap.exe" --output "$audit/support-comparison-$edge"
    if ($LASTEXITCODE -ne 0) { throw "Reconstruction failed at $edge px" }
}
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval"
& $python -X utf8 scripts/evaluate_eth3d_support_pair.py `
    --reference "$scan/scan1.ply" --scan-pose "$scan/scan_alignment.mlp" `
    --input-cameras "$root/inputs/pipes_dslr_undistorted/pipes/dslr_calibration_undistorted" `
    --depth-cameras "$root/inputs/pipes_dslr_jpg/pipes/dslr_calibration_jpg" `
    --depth-dir "$root/inputs/pipes_dslr_depth/pipes/ground_truth_depth" `
    --alignment "$root/run-1200/alignment.json" `
    --baseline docs/geometry-evaluation-evidence/eth3d-pipes-4050-resolution-visibility.json `
    --patchmatch-evidence docs/geometry-evaluation-evidence/eth3d-pipes-4050-patchmatch-depth.json `
    --arm "1600=$audit/support-comparison-1600" --arm "1200=$audit/support-comparison-1200" `
    --output "$audit/paired-support-results.json"
```
