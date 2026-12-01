# 第 29 篇　Pipes 可见区覆盖在估深、融合和网格阶段的变化

## 对照口径

复用第 28 篇的 1200 与 1600 px 跑次，每组读取已有的 **14 张 PatchMatch 几何深度图**、`fused.ply`、`mesh.ply` 和稠密相机模型。评测分母仍为同一批 **11,372,580 个有至少两张照片支持可见的扫描点**。沿用此前的固定模型到扫描相似变换和 2、5、10 cm 三档容差。前端、Worker 和 COLMAP 重建参数未参与本次离线诊断。 [原分辨率对照](28-eth3d-pipes-resolution-ablation.md) · [可见范围定义](27-eth3d-pipes-visible-coverage.md)

| 阶段 | 几何样本 |
| --- | --- |
| PatchMatch 深度 | 对每张几何深度图的有限正深度像素反投影，汇总 14 视角样本。样本按像素计，同一表面可由多个视角重复贡献。 |
| 融合点云 | 读取全部 PLY 顶点，按点计。 |
| Poisson 网格 | 按三角面面积采样 500,000 点，固定种子 43。 |

COLMAP 3.13 的融合使用零起始整数列、行以及相机轴向深度。稠密模型导出的内参以模型记录尺寸为基准，先按实际深度图宽、高分别缩放。设缩放后的内参为 $K_d$，相机外参为 $R,t$，模型到扫描变换的线性项和平移为 $A,b$，则反投影为 $X_{\rm scan}=A R^\top(zK_d^{-1}[u,v,1]^\top-t)+b$。按第 28 篇一致的预测裁选规则保留无参考支持的样本，并排除可关联至可见区外参考的样本。实际脚本验证了参考和深度文件摘要、分组计数，以及点云、网格的全部既有可见区分数。 [COLMAP 3.13 融合坐标与反投影](https://github.com/colmap/colmap/blob/3.13.0/src/colmap/mvs/fusion.cc) · [深度文件格式](https://colmap.github.io/format.html#depth-and-normal-maps)

设 $H_D,H_F,H_M$ 为同一组扫描点在指定容差下，分别被深度、融合、网格样本覆盖的下标集合。每次转换同时报告从 $H_{\text{前}}\setminus H_{\text{后}}$ 丢掉的参考点，以及 $H_{\text{后}}\setminus H_{\text{前}}$ 新达到容差的参考点。新达到容差可能来自融合坐标移动、连续表面补插或采样差异。双向距离误差同时给出 10 cm 以内样本的中位数、P95，以及对全组距离以 10 cm 封顶的平均值。后者将超过 10 cm 的点计作 10 cm，保留覆盖缺失对指标的影响。

## 共同可见区的覆盖与精度

| 稠密长边 | 阶段 | 裁选前样本数 | 2 cm 命中扫描点 | 2 cm 精度 | 2 cm 完整度 | 2 cm F-score | 5 cm 完整度 | 10 cm 完整度 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1200 px | PatchMatch 深度 | 5,128,097 | 3,770,108 | 68.06% | 33.15% | 44.58% | 42.64% | 48.98% |
| 1200 px | 融合点云 | 281,341 | 2,525,158 | 74.61% | 22.20% | 34.22% | 33.14% | 40.23% |
| 1200 px | Poisson 网格 | 500,000 | 2,150,309 | 48.05% | 18.91% | 27.14% | 23.15% | 25.82% |
| 1600 px | PatchMatch 深度 | 8,226,969 | 3,807,894 | 72.16% | 33.48% | 45.74% | 42.46% | 48.62% |
| 1600 px | 融合点云 | 457,310 | 2,690,765 | 78.22% | 23.66% | 36.33% | 33.65% | 40.61% |
| 1600 px | Poisson 网格 | 500,000 | 2,433,186 | 46.96% | 21.40% | 29.40% | 25.44% | 28.17% |

1600 px 的有效深度像素增加约 60.4%，2 cm 下净增 37,786 个命中扫描点（+0.33 个百分点），5 cm 和 10 cm 下的深度完整度分别略降 0.17 和 0.37 个百分点。观测样本增加带来的净覆盖扩张有限。融合点云和网格在 2 cm 下的完整度分别改善 1.46 和 2.49 个百分点。按完整度净变化拆开，融合相对深度少损失 1.12 个百分点，网格相对融合少损失 1.03 个百分点。各阶段精度的分母依次为像素观测、融合点、表面积样本，完整度和下节的点级变化直接使用同一参考分母。

## 覆盖在哪个阶段丢失

| 稠密长边 | 容差 | 深度 → 融合丢失 | 深度 → 融合新增 | 融合 → 网格丢失 | 融合 → 网格新增 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1200 px | 2 cm | 1,245,062 | 112 | 677,141 | 302,292 |
| 1200 px | 5 cm | 1,079,674 | 13 | 1,290,326 | 153,942 |
| 1200 px | 10 cm | 995,149 | 0 | 1,709,465 | 70,409 |
| 1600 px | 2 cm | 1,117,170 | 41 | 643,990 | 386,411 |
| 1600 px | 5 cm | 1,001,900 | 1 | 1,147,176 | 213,415 |
| 1600 px | 10 cm | 911,061 | 0 | 1,522,318 | 107,709 |

在 2 cm 容差下，几何深度阶段已分别缺失 7,602,472 和 7,564,686 个可见扫描点，占分母的 66.85% 和 66.52%。后续最大净损失发生在融合，分别下降 **10.95 和 9.82 个百分点**。网格化又净损失 3.30 和 2.26 个百分点，且改变了覆盖的位置。容差放宽到 10 cm 后，网格化造成的净损失为 **14.41 和 12.44 个百分点**，超过融合的 8.75 和 8.01 个百分点。宽容差下仍存在较大的网格覆盖缺口。

下表按阶段命中情况拆分 2 cm 下最终网格漏掉的点，每行三类互斥，合计为网格缺失总数。第三类包含融合命中过的所有网格缺失点。

| 稠密长边 | 网格缺失总数 | 三阶段均未命中 | 仅深度命中 | 融合命中过 |
| ---: | ---: | ---: | ---: | ---: |
| 1200 px | 9,222,271 | 7,516,872（81.51%） | 1,028,258（11.15%） | 677,141（7.34%） |
| 1600 px | 8,939,394 | 7,430,049（83.12%） | 865,355（9.68%） | 643,990（7.20%） |

## 双向距离误差

表中单位均为 mm。中位数和 P95 只使用距离在 100 mm 内的样本。封顶均值使用整个对应分母。

| 稠密长边 | 阶段 | 预测 → 扫描中位数 / P95 | 预测 → 扫描封顶均值 | 扫描 → 预测中位数 / P95 | 扫描 → 预测封顶均值 |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1200 px | PatchMatch 深度 | 8.59 / 62.07 | 23.32 | 11.25 / 76.08 | 61.20 |
| 1200 px | 融合点云 | 7.67 / 53.16 | 19.46 | 17.07 / 81.78 | 70.47 |
| 1200 px | Poisson 网格 | 15.18 / 85.44 | 37.61 | 9.72 / 72.31 | 79.07 |
| 1600 px | PatchMatch 深度 | 7.48 / 57.89 | 21.20 | 10.44 / 76.08 | 61.19 |
| 1600 px | 融合点云 | 6.72 / 49.71 | 18.06 | 15.22 / 81.55 | 69.72 |
| 1600 px | Poisson 网格 | 14.71 / 86.53 | 40.01 | 9.40 / 70.97 | 76.91 |

融合提高了 2 cm 精度并降低了预测到扫描的封顶误差，以较低的参考覆盖为代价。Poisson 网格对其覆盖到的部分可给出较小的扫描到预测中位距离，整体扫描到预测的封顶误差却最高。这两项各自反映局部贴合程度和全组覆盖。1600 px 网格的扫描侧封顶误差有所降低，预测侧封顶误差增加，和该网格完整度上升、精度下降一致。

## 归因边界

现有几何深度图是 PatchMatch 的几何一致性处理之后的产物。距离超阈包括几何缺失和位置偏差，逐点转换也包含融合坐标变化和网格离散采样的影响。本次实验可把主要获取缺口定位到**几何深度图输出之前或当时**，并量化后续两步的额外损失。光度估深初始失败与几何一致性拒绝各占多少，仍需要配对对照。网格样本的名义间距约为 6.69／7.38 mm，独立近三角面距离可用于排查离散采样的影响。本次只比较同一场景的两份已有产物，没有新的硬件消融或跨场景复现。

第 30 篇在同一分母上补做了光度深度与几何深度的配对，并通过固定原始光度深度量化最终有效像素掩膜的影响。 [光度与几何深度对照](30-eth3d-pipes-patchmatch-depth-comparison.md)

## 复算与证据

从仓库根目录执行。使用 F 盘已有 Python 依赖、CUDA COLMAP 和原始数据，`model_converter` 只转换稠密相机模型的文件格式。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$env:OPENBLAS_NUM_THREADS = '1'
foreach ($edge in 1200, 1600) {
    $run = Join-Path $root "run-$edge"
    New-Item -ItemType Directory -Force "$run/dense-camera-txt" | Out-Null
    & "$root/tools/bin/colmap.exe" model_converter `
        --input_path "$run/dense/sparse" --output_path "$run/dense-camera-txt" --output_type TXT
    if ($LASTEXITCODE -ne 0) { throw "COLMAP camera export failed for $edge px" }
}
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval"
$inputCameras = "$root/inputs/pipes_dslr_undistorted/pipes/dslr_calibration_undistorted"
$depthCameras = "$root/inputs/pipes_dslr_jpg/pipes/dslr_calibration_jpg"
& .\data\local-frontend\.venv\Scripts\python.exe -X utf8 -u scripts/evaluate_eth3d_stages.py `
    --reference "$scan/scan1.ply" --scan-pose "$scan/scan_alignment.mlp" `
    --input-cameras $inputCameras --depth-cameras $depthCameras `
    --depth-dir "$root/inputs/pipes_dslr_depth/pipes/ground_truth_depth" `
    --alignment "$root/run-1200/alignment.json" `
    --baseline docs/geometry-evaluation-evidence/eth3d-pipes-4050-resolution-visibility.json `
    --arm "1200=$root/run-1200" --arm "1600=$root/run-1600" --output "$root/paired-stage-audit.json"
```

两个跑次的点云、网格各三档分数及命中计数均与上轮一致。两组各三档容差的相邻转换均满足“前一阶段命中数 − 丢失 + 新增 = 后一阶段命中数”，三类网格缺失与网格总缺失逐组相符。深度图、照片、点云和网格继续存放于 F 盘的本地数据目录。 [逐视角深度摘要、全部评分与误差](../geometry-evaluation-evidence/eth3d-pipes-4050-stage-coverage.json) · [诊断脚本](../../scripts/evaluate_eth3d_stages.py)

后端运行 `python -X utf8 -m pytest -q --disable-warnings`，216 项通过。新增 3 项验证反投影坐标约定、命中转换计数和误差封顶规则。前端运行 `npm --prefix frontend run build`，生产构建通过。 [回归测试](../../backend/tests/test_eth3d_stages.py)
