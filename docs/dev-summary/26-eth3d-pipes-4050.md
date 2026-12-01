# 第 26 篇　RTX 4050 真实照片重建与 ETH3D 扫描对照

2026 年 11 月 30 日在 Windows 本地完成一组 ETH3D Pipes 重建。使用 RTX 4050 Laptop GPU 运行 CUDA COLMAP，评测对象为同一组照片产生的融合点云和 Poisson 网格。几何评分使用项目在 [PR #5](https://github.com/NeverPAN/SchoolProject/pull/5) 合入的离线脚本。整个实验在 F 盘工作区完成。

## 数据和预定协议

Pipes 是 ETH3D 高分辨率多视图训练集中的室内场景。使用全部 **14 张**官方去畸变 DSLR JPEG，尺寸 **6220 × 4141**。评测参考为 `pipes_dslr_scan_eval.7z` 内的激光扫描 `scan1.ply`，共 **11,482,717 个点**。照片和评测扫描压缩包分别为 145,321,540 和 53,851,871 字节。下载地址、归档 SHA-256 和逐张照片 SHA-256 记入[运行记录](../geometry-evaluation-evidence/eth3d-pipes-4050-run.json)。 [ETH3D 数据与扫描](https://www.eth3d.net/datasets)

| 项目 | 本次设置 |
| --- | --- |
| 环境 | Windows 11 10.0.26200，RTX 4050 Laptop GPU，6141 MiB 显存，驱动 592.00，23.6 GiB 系统内存 |
| COLMAP | 官方 3.13.0 Windows CUDA 包，构建提交 `0b31f98`，压缩包 SHA-256 与官方公布值一致 |
| 输入与 SfM | 仅将 14 张 JPEG 传给 COLMAP，单 `PINHOLE` 相机，SIFT 特征阶段最长边 2000 px，GPU 0 上全对匹配，增量 Mapper 求位姿 |
| 稠密与融合 | 去畸变与稠密最长边 1200 px，单 GPU 0，PatchMatch 5 次迭代及几何一致性，融合最少 3 个支持像素 |
| 网格 | Poisson depth 9、trim 10、CPU 4 线程，输出 PLY |
| 独立评分 | 全部扫描和融合点均参与，网格面积均匀采样 500,000 点。参考种子 42，网格种子 43。阈值固定为 0.02、0.05、0.10 m |

本次直接运行 COLMAP CLI，覆盖项目所用的核心 SfM、MVS 和 Poisson 阶段。所有建模命令完成后，以同一参考和固定变换比较两个产物。 [COLMAP 3.13.0 发布文件](https://github.com/colmap/colmap/releases/expanded_assets/3.13.0) · [COLMAP 命令行](https://colmap.github.io/cli.html)

## 对齐与独立性

按照片文件名匹配全部 14 组相机，计算各相机中心 $C=-R^\top t$。用这些中心拟合统一正尺度的最小二乘相似变换 $S$，将本次 SfM 坐标送到 ETH3D 标定世界坐标。官方 `scan_alignment.mlp` 给出从原生扫描坐标到该世界坐标的变换 $M$。评分时将同一个 $M^{-1}S$ 传给两个预测产物，直接使用原始 `scan1.ply` 为参考。扫描点未参与重建或对齐拟合。

尺度为 **0.238607 m／模型单位**。14 个相机中心拟合残差的 RMSE 为 **6.79 mm**，逐个留出相机后的预测残差 RMSE 为 **8.23 mm**，P95 为 **13.93 mm**。这组误差反映相机对齐的稳定性，在解读 2 cm 结果时应纳入考虑。 [对齐矩阵与逐相机残差](../geometry-evaluation-evidence/eth3d-pipes-4050-alignment.json) · [COLMAP 相机坐标约定](https://colmap.github.io/format.html#images-txt)

## 运行表现

- **14/14 张**注册，生成 **1,690** 个稀疏点，平均重投影误差 **0.742 px**。14 张均生成了几何深度图。
- 特征提取 **2.84 s**，全对匹配 **0.45 s**，Mapper **3.48 s**，去畸变 **2.59 s**，PatchMatch **205.68 s**，融合 **3.32 s**，Poisson **2.29 s**。九条命令累计 **220.93 s（3 分 41 秒）**，包含导出相机和分析稀疏模型，不含下载和几何评分。
- PatchMatch 约每 2 s 采样一次显卡，共 **101 次**。整卡显存最高采样值 **436 MiB**，GPU 利用率均值 **95.47%**、最高 **100%**。这是该次配置的设备级记录。 [逐阶段命令和 GPU 采样](../geometry-evaluation-evidence/eth3d-pipes-4050-run.json)

## 扫描对照结果

融合输出 **281,341 个点**。Poisson 输出 **21,339 个顶点、39,998 个三角面**。同一坐标变换下，评测样本为全部融合点及 500,000 个网格表面样本，两个候选使用同样的 11,482,717 个扫描点作为完整度分母。

| 容差 | 模型 | 精度 | 完整度 | F-score |
| --- | --- | ---: | ---: | ---: |
| 2 cm | 融合点云 | 74.56% | 21.99% | 33.97% |
| 2 cm | Poisson 网格 | 47.97% | 18.73% | 26.94% |
| 5 cm | 融合点云 | 88.49% | 32.84% | 47.90% |
| 5 cm | Poisson 网格 | 67.43% | 22.93% | 34.23% |
| 10 cm | 融合点云 | 93.76% | 39.90% | 55.97% |
| 10 cm | Poisson 网格 | 86.40% | 25.59% | 39.48% |

2 cm 下，281,341 个点云点中有 209,761 个足够靠近扫描，扫描中有 2,525,413 个点被点云覆盖。网格的对应阈内计数为 239,834 和 2,150,845。点云精度高于完整度，阈外参考点多于已覆盖参考点。当前网格在三个阈值下得分均低于同源点云。两者的预测分母分别按点数和表面积计算，结论限于这组结果和协议。 [评分原始 JSON](../geometry-evaluation-evidence/eth3d-pipes-4050-quality.json)

为减少全扫描逐点查询的开销，本次在 F 盘用轻量包装调用合入版 `evaluate_geometry.main()`，保留其几何加载、采样、计数和 F-score 计算。最近邻的查询上限设为 10 cm，所有超过 10 cm 的样本仍计入分母，并在三个阈值下都视为阈外。因此三项分数与无上限近邻查询使用同一判据。另一遍有界查询核对了六行阈内计数。连续距离均值、中位数和 P95 在本次记录中留空。

## 有效性边界

该分数采用项目的全扫描双向近邻协议。ETH3D 官方工具还处理遮挡和真值缺测，排行榜有自己的评测规则。本地网格比较受有限采样影响，本次名义采样间距为 6.69 mm。相机对齐误差、点云密度、可见范围和 mesh 参数均可能影响结果。本轮只有一个场景及一套参数，可验证 4050 能完成该规模实验，并提供今后同协议对照的基线。 [ETH3D 官方评测工具](https://github.com/ETH3D/multi-view-evaluation)

后续使用同一模型和照片进行可见性分解。2 cm 下，点云全扫描完整度为 21.99%，至少两张照片可见的区域为 22.20%。缺失以多视角可见区域为主。 [可见区域复核](27-eth3d-pipes-visible-coverage.md)

## 复现

从项目根目录运行。重建的逐阶段参数和图片摘要见[运行记录](../geometry-evaluation-evidence/eth3d-pipes-4050-run.json)。以下命令复评此次保存在 F 盘的同一组产物。也可直接用 `scripts/evaluate_geometry.py` 运行相同参数，同时计算全量距离分布，所需时间更长。若重跑照片建模，应使用新建工作目录，并按同一规则由新相机求对齐矩阵。

```powershell
$root = 'data/eth3d-pipes-4050'
$run = "$root/run-1200"
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval/scan1.ply"
$py = '.\data\local-frontend\.venv\Scripts\python.exe'
& $py -X utf8 "$root/evaluate_thresholds.py" --reference $scan `
    --reference-id ETH3D-Pipes-high-res-training-dslr-scan-eval --unit m `
    --alignment "$run/alignment.json" --prediction "fused=$run/fused.ply" `
    --prediction "poisson=$run/mesh.ply" --threshold 0.02 --threshold 0.05 `
    --threshold 0.10 --samples 500000 --seed 42 --output "$run/quality-recheck.json"
```

本地目录保存原始照片、扫描、CUDA 工具、阶段日志和模型。Git 归档运行、对齐、评分记录和本文。
