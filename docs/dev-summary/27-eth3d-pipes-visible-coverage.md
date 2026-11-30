# 第 27 篇　Pipes 可见区域完整度与缺失归因

## 结论

复用第 26 篇的 **14 张相同照片、融合点云和 Poisson 网格**。在原评分的 11,482,717 个扫描点中，**只有 1,297 个（0.0113%）在全部输入画面之外**。经过独立深度复核，**11,372,580 个（99.04%）在至少两张输入照片中可见**。把分母限于这些多视角可见点后，2 cm 容差下点云完整度为 **22.20%**，全扫描口径为 **21.99%**。扫描范围只能解释很少的缺失。点云和网格在已有多视角观测的区域仍大量未达容差。 [原始可见性与分组统计](../geometry-evaluation-evidence/eth3d-pipes-4050-visibility.json)

## 方法

继续使用 ETH3D Pipes 评测扫描 `scan1.ply` 及其 `scan_alignment.mlp`。ETH3D 的多视图评测点云生成流程本身会依据多图观测筛选扫描点。本轮专门对上一次作为分母的这份评测扫描复核，结论限于该文件。补充下载 `pipes_dslr_depth.7z` 和 `pipes_dslr_jpg.7z`，后者提供与深度配套的原始相机标定。两套标定的 14 个文件名与上次重建输入完全一致，同一照片的官方外参也完全一致。原始照片的官方深度按其 `THIN_PRISM_FISHEYE` 内参读取，使用的是对应曝光的 6048 × 4032 行优先浮点深度。此前的重建输入保持为官方去畸变图。 [ETH3D 文件与相机模型](https://www.eth3d.net/documentation) · [ETH3D 真值生成代码](https://github.com/ETH3D/dataset-pipeline)

先用扫描位姿 $M$ 将扫描点 $X$ 变到 ETH3D 世界坐标，再用第 $i$ 张相机的 $R_i,t_i$ 得到相机坐标 $X_i=R_iM(X)+t_i$。若点在相机前方，按去畸变相机内参判断是否落入实际输入画面。对于落入画面的点，再投影到同一曝光的有畸变参考深度图，用像素周围 $3\times3$ 邻域比较相机轴向深度。主协议用 **2 cm 深度差**判可见，并用 1、5 cm 重算敏感性。一个视角的中心像素有有限正深度，且全部有限邻域深度都比扫描点更近、差值超过容差时，记录该视角有前景遮挡证据。

每个扫描点只归入一组。依次区分全部画面外、仅一张照片支持可见、至少两张支持可见、全部相交画面有前景遮挡证据，以及证据不足。缺失的参考深度不会自动归入画面外或遮挡。几何覆盖用独立的最近邻距离容差计算，保持上次的坐标变换、网格样本数和随机种子。对任一组 $G_i$，报告 $C_{i,\epsilon}=\#\{g\in G_i:d(g,P)\le\epsilon\}/|G_i|$。已验证各组分子与分母相加后，两个模型在 2、5、10 cm 下均精确复现原全扫描计数。

## 缺失由哪些点组成

主协议为 2 cm 深度可见性门槛及 2 cm 几何覆盖容差。

| 参考点分类 | 扫描点数 | 点云未达容差 | 网格未达容差 |
| --- | ---: | ---: | ---: |
| 全部输入画面外 | 1,297 | 1,297 | 1,297 |
| 有证据显示在所有相交视图均被前景挡住 | 0 | 0 | 0 |
| 仅一张照片支持可见 | 108,837 | 108,584 | 108,311 |
| 至少两张照片支持可见 | 11,372,580 | 8,847,420 | 9,222,261 |
| 深度证据不足 | 3 | 3 | 3 |
| 合计 | 11,482,717 | 8,957,304 | 9,331,872 |

点云的未达容差项中，**98.77%** 来自至少两张照片可见区域，**1.21%** 来自仅一张照片支持可见的区域，**0.0145%** 在全部画面之外。网格未达容差项的多视角可见占比为 **98.83%**。在深度可见性容差从 1 cm 改到 5 cm 时，多视角可见点数为 11,372,357 至 11,372,647，画面外点数始终为 1,297。1 cm 下有 24 个点得到全视角前景证据，主协议下为 0。点云和网格的 2 cm 多视角完整度分别稳定在 22.20% 和 18.91%。

| 几何容差 | 点云全扫描 | 点云多视角可见 | 网格全扫描 | 网格多视角可见 |
| --- | ---: | ---: | ---: | ---: |
| 2 cm | 21.99% | 22.20% | 18.73% | 18.91% |
| 5 cm | 32.84% | 33.14% | 22.93% | 23.15% |
| 10 cm | 39.90% | 40.23% | 25.59% | 25.82% |

至少两视角通过深度核对说明原始照片有观测机会。成功重建还取决于可匹配的纹理、相对视角、估深分辨率和融合阈值。这里的「未达到容差」包括没生成对应几何和几何偏差超阈值两种情况。即使放宽到 10 cm，点云仍有 6,796,872 个多视角可见参考点未达容差，覆盖问题已存在于 Poisson 之前。现有对照尚未分离 PatchMatch、融合及场景难匹配各自的贡献。所有比例按扫描点数计，受扫描密度和选定的参考几何影响。此为本地可见性诊断口径，复现条件与 ETH3D 排行榜分别保存。

## 本地资源与集群判断

**目前没有证据把低完整度归因于 4050 资源不足。** 同一组模型在 1200 px 稠密配置下完成了 14 个深度图，PatchMatch 期间整卡显存最高采样值为 **436 MiB／6141 MiB**，GPU 平均利用率 **95.47%**。该设置具有观测到的显存余量，显卡忙碌主要体现在计算时间。单纯切换到 A800 并维持同一模型、分辨率与参数，当前证据只支持预期更快地执行，几何改善尚无对照。更高分辨率或较大的视图工作集可能改善部分细结构，并可通过控制分辨率的本地 1200 对 1600 像素对照验证。若这种变化带来可复现收益，高分辨率或更大数据集受显存或时间限制时，集群才适合作为进一步测试环境。本轮没有使用集群。 [原重建与显卡采样](26-eth3d-pipes-4050.md)

## 复现与验证

使用同一 F 盘工作区及第 26 篇产物。原数据和工具仍放在 `data/eth3d-pipes-4050/`，入库材料为统计、输入摘要、评测代码和文档。源相机与深度文件内容摘要见 [JSON 证据](../geometry-evaluation-evidence/eth3d-pipes-4050-visibility.json)。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$env:OPENBLAS_NUM_THREADS = '1'
$run = "$root/run-1200"
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval"
$inputCameras = "$root/inputs/pipes_dslr_undistorted/pipes/dslr_calibration_undistorted"
$depthCameras = "$root/inputs/pipes_dslr_jpg/pipes/dslr_calibration_jpg"
$depth = "$root/inputs/pipes_dslr_depth/pipes/ground_truth_depth"
$py = '.\data\local-frontend\.venv\Scripts\python.exe'
& $py -X utf8 scripts/evaluate_eth3d_visibility.py --reference "$scan/scan1.ply" `
    --scan-pose "$scan/scan_alignment.mlp" --input-cameras $inputCameras `
    --depth-cameras $depthCameras --depth-dir $depth --run-manifest "$run/run.json" `
    --alignment "$run/alignment.json" --prediction "fused=$run/fused.ply" `
    --prediction "poisson=$run/mesh.ply" --depth-tolerance 0.01 --depth-tolerance 0.02 `
    --depth-tolerance 0.05 --threshold 0.02 --threshold 0.05 --threshold 0.10 `
    --samples 500000 --seed 42 --output "$run/visibility-recheck.json"
```

后端 `python -X utf8 -m pytest -q --disable-warnings` 共 **212 项通过**。新增 4 项覆盖前向投影与镜头模型、深度一致与遮挡、缺失深度、分组计数和 JSON 输出。

后续以本篇的 11,372,580 个多视角可见参考点固定分母，完成 1200 和 1600 px 应用范围内的单因素对照，分别记录两个方向均限定在该评测范围的完整度、F-score 及资源成本。 [分辨率对照](28-eth3d-pipes-resolution-ablation.md)
