# 第 31 篇　Pipes 几何一致性筛选的逐规则归因

## 实验口径

沿用 1200、1600 px 跑次各 14 张去畸变图、稠密相机、光度深度和法向初始化、固定扫描对齐，以及 **11,372,580 个至少两视角支持可见的扫描点**。照原日志使用 COLMAP 3.13.0、5 次迭代、窗口半径 5、窗口步长 1。诊断程序仅重新计算几何估深，原始跑次的文件留存于 F 盘。评测沿用 2、5、10 cm 容差、可见参考区域裁选规则和双向最近样本误差。 [原分辨率对照](28-eth3d-pipes-resolution-ablation.md) · [光度深度和几何深度对照](30-eth3d-pipes-patchmatch-depth-comparison.md)

在同一次几何估深的 GPU 末次扫描中，先保存刚选定的深度，再记录每个源视角对同一候选的四个失败标记。正常执行 COLMAP 的输出筛选。`pre.bin` 保存筛选前深度，`geometric.bin` 保存同一次筛选后的深度，`failures.bin` 按源视角分层保留标记，`.sources.txt` 记录分层对应的照片名。原始阈值判断仍决定正常几何输出。 [COLMAP 3.13 末次扫描](https://github.com/colmap/colmap/blob/3.13.0/src/colmap/mvs/patch_match_cuda.cu#L1064-L1127)

| 逐源视角条件 | 原有判定 | 反事实 |
| --- | --- | --- |
| 最小三角化角 | 源相机与参考相机在候选点的视线夹角达到 3° | 忽略失败标记 1 |
| 法向朝向 | 候选法向与源视线观看方向的判定余弦为正 | 忽略失败标记 2 |
| 光度选择概率 | 末次扫描的源视角选择概率达到 NCC 参数 0.1 映射出的概率阈值 | 忽略失败标记 4 |
| 几何回投误差 | 参考候选投影到源视角，借助其光度深度回投后的像素距离不超过 1 px | 忽略失败标记 8 |
| 最少一致源视角 | 至少 2 个源视角在同一候选上通过全部条件 | 将门槛从 2 降到 1 |

设像素 $p$ 在源视角 $v$ 对规则 $j$ 的通过标记为 $b_j(p,v)\in\{0,1\}$，正常支持数为 $s(p)=\sum_v\prod_j b_j(p,v)$，输出保留 $s(p)\ge 2$ 的候选。只放宽某一条逐视角条件时，对每个拒绝候选去掉对应因子，重新计数。满足余下条件且达到支持数量的像素，以原候选深度加回正常几何输出。按同一组扫描点计数恢复的命中，并重算精度、完整度、F-score 和双向距离。不同反事实可恢复同一个点，计数不能相加。最少支持数的评估是从 2 降为 1，保留至少一次跨视角验证。固定估深候选的反事实衡量末端筛选门槛的直接影响，几何代价项在估深时的影响属于另一实验。

复算要求逐图验证，按拒绝原因和 2 视角门槛重建布尔掩膜后，应用掩膜的保存深度必须逐像素等于实际筛选输出。这样能区分筛选移除的候选与前一轮光度或几何估深所致的深度变化。

## 同次筛选造成的覆盖损失

| 长边 | 容差 | 筛选前命中 | 筛选后命中 | 丢失扫描点 | 完整度前 → 后 | 精度前 → 后 | F-score 前 → 后 |
| ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| 1200 px | 2 cm | 7,287,494 | 3,772,211 | 3,515,283 | 64.08% → 33.17% | 37.04% → 68.06% | 46.95% → 44.60% |
| 1200 px | 5 cm | 10,496,985 | 4,853,737 | 5,643,248 | 92.30% → 42.68% | 49.27% → 84.66% | 64.24% → 56.75% |
| 1200 px | 10 cm | 11,318,813 | 5,572,998 | 5,745,815 | 99.53% → 49.00% | 56.97% → 91.79% | 72.46% → 63.90% |
| 1600 px | 2 cm | 7,669,266 | 3,806,056 | 3,863,210 | 67.44% → 33.47% | 36.88% → 72.15% | 47.68% → 45.72% |
| 1600 px | 5 cm | 10,812,527 | 4,821,097 | 5,991,430 | 95.08% → 42.39% | 47.30% → 86.22% | 63.17% → 56.84% |
| 1600 px | 10 cm | 11,346,702 | 5,521,459 | 5,825,243 | 99.77% → 48.55% | 54.21% → 92.34% | 70.25% → 63.64% |

1200 px 的有效像素从 **13,417,758** 降到 **5,129,082**，1600 px 从 **23,831,196** 降到 **8,228,663**。以相同的扫描点为分母，2 cm 的完整度分别下降 **30.91 和 33.97 个百分点**。这一同次实验中，筛选提高预测精度，也降低了两组各容差下的 F-score。

## 各条规则能恢复多少覆盖

每行只改变表中所列规则。“加回像素”计入多视角的重复预测，“新增命中”在固定扫描点集合上按点计数。

| 长边 | 单独放宽的规则 | 加回像素 | 新增命中 2／5／10 cm | 2 cm 完整度增量 |
| ---: | --- | ---: | ---: | ---: |
| 1200 px | 最小三角化角 | 0 | 0／0／0 | 0.00 个百分点 |
| 1200 px | 法向朝向 | 64,411 | 27,169／21,879／25,940 | 0.24 个百分点 |
| 1200 px | 光度选择概率 | 202,656 | 132,548／164,493／158,505 | 1.17 个百分点 |
| 1200 px | 几何回投误差 | 3,469,197 | 1,162,140／1,425,943／1,959,180 | 10.22 个百分点 |
| 1200 px | 最少一致源视角 2 → 1 | 2,910,933 | 1,870,047／2,951,359／3,983,201 | 16.44 个百分点 |
| 1600 px | 最小三角化角 | 0 | 0／0／0 | 0.00 个百分点 |
| 1600 px | 法向朝向 | 101,907 | 22,857／19,891／19,713 | 0.20 个百分点 |
| 1600 px | 光度选择概率 | 370,616 | 165,295／230,273／247,982 | 1.45 个百分点 |
| 1600 px | 几何回投误差 | 6,037,696 | 1,109,073／1,250,556／1,717,246 | 9.75 个百分点 |
| 1600 px | 最少一致源视角 2 → 1 | 5,020,125 | 1,884,523／2,920,093／4,065,818 | 16.57 个百分点 |

**两档分辨率和三档容差下，要求至少两个一致源视角是影响扫描点覆盖最大的门槛。** 改为至少一个一致源视角时，2 cm 下分别恢复约 187 万和 188 万个扫描点。单独去掉几何回投误差门槛可加回更多像素，但恢复的扫描点少于支持数放宽。三角化角在其余条件按原值保留时没有独立恢复任何像素。两组分别有 2,208,157 和 3,753,562 个被拒绝的深度像素可由多种单规则放宽恢复，所以上表的覆盖恢复数不能相加。

## 误差与精度代价

距离单位为 mm。封顶均值将超过 100 mm 的距离记为 100 mm，统计整个对应分母。中位数和 P95 则仅使用 100 mm 内的样本。

| 长边 | 阶段 | 预测 → 扫描中位数／P95／封顶均值 | 扫描 → 预测中位数／P95／封顶均值 |
| ---: | --- | ---: | ---: |
| 1200 px | 筛选前 | 11.74／76.94／55.39 | 13.33／56.12／19.55 |
| 1200 px | 筛选后 | 8.59／62.11／23.33 | 11.26／76.19／61.19 |
| 1600 px | 筛选前 | 10.25／76.17／56.87 | 12.14／49.18／17.38 |
| 1600 px | 筛选后 | 7.48／57.91／21.21 | 10.41／76.31／61.24 |

| 长边 | 单独放宽的规则 | 新增预测精度（2 cm） | 新增预测 → 扫描封顶均值 | 合并结果精度／完整度／F-score（2 cm） | 合并结果双向封顶均值（预测侧／扫描侧） |
| ---: | --- | ---: | ---: | --- | ---: |
| 1200 px | 最小三角化角 | — | — | 68.06%／33.17%／44.60% | 23.33／61.19 |
| 1200 px | 法向朝向 | 51.17% | 34.96 | 67.85%／33.41%／44.77% | 23.47／60.99 |
| 1200 px | 光度选择概率 | 70.23% | 26.50 | 68.14%／34.33%／45.66% | 23.45／59.90 |
| 1200 px | 几何回投误差 | 29.26% | 59.35 | 52.41%／43.39%／47.48% | 37.85／48.98 |
| 1200 px | 最少一致源视角 2 → 1 | 37.53% | 50.97 | 57.01%／49.61%／53.06% | 33.33／37.33 |
| 1600 px | 最小三角化角 | — | — | 72.15%／33.47%／45.72% | 21.21／61.24 |
| 1600 px | 法向朝向 | 53.36% | 33.09 | 71.92%／33.67%／45.86% | 21.35／61.07 |
| 1600 px | 光度选择概率 | 77.81% | 21.60 | 72.39%／34.92%／47.11% | 21.23／59.44 |
| 1600 px | 几何回投误差 | 31.78% | 57.33 | 55.07%／43.22%／48.43% | 36.49／50.28 |
| 1600 px | 最少一致源视角 2 → 1 | 41.60% | 48.03 | 60.58%／50.04%／54.81% | 31.37／37.04 |

将最少一致源视角降到 1 时，两组的几何深度 F-score 从 44.60% 和 45.72% 升至 53.06% 和 54.81%。预测精度分别下降到 57.01% 和 60.58%，新增候选的预测到扫描封顶误差约为 51 和 48 mm。该结果量化了放宽后新增的覆盖及位置误差，评测止于深度图反投影阶段，后续融合和网格的效果需另行实跑。

## 核验与适用范围

第 32 篇在同次末次扫描的深度和法向基础上补做了门槛 2→1 的融合与 Poisson 网格对照。 [后续点云和网格实验](32-eth3d-pipes-support-fusion-mesh.md)

两档共 28 张参考图的拒绝记录均逐像素还原了实际筛选后的深度值。每档核对了 48 份文件的摘要，涵盖去畸变照片、稠密相机、初始化文件及配置，14 个参考视图的 PatchMatch 参数和对应源视角集合均与原跑次一致。WSL2 与原 Windows 二进制的自动源视角顺序不同，输出深度文件的摘要也不同。2 cm 下诊断跑次的筛选后完整度为 33.17% 和 33.47%，原跑次为 33.15% 和 33.48%。本篇使用诊断跑次内部同一候选的筛选前后差来计算损失。跨场景影响仍取决于照片布局、标定、表面纹理及预设阈值。 [逐组评分、图像摘要与构建指纹](../geometry-evaluation-evidence/eth3d-pipes-4050-filter-rules.json)

## 复算与文件位置

诊断程序基于 COLMAP `3.13.0` 对应的 `0b31f98133b470eae62811b557dc2bcff1e4f9a5` 构建。补丁只用于本次独立实验，构建目标为 `pipes_patchmatch_audit`。本机在 WSL2 下使用原有 CUDA 12.6.85，NVIDIA RTX 4050 的架构为 `sm_89`，依赖缓存和构建目录位于 F 盘上的 Linux 文件系统镜像。原始输入和追踪输出均位于 F 盘 `data/eth3d-pipes-4050/`。 [诊断程序补丁](../../scripts/patches/colmap-3.13-pipes-filter-audit.patch)

从固定版本的新 COLMAP 源码应用诊断补丁时，使用 `git apply --unidiff-zero`。在准备好 CMake、Ninja、C++ 编译器、COLMAP 依赖和 CUDA 后，按如下方式构建。示例中的包目录与构建目录均指向 F 盘上的 Linux 文件系统。

```bash
cmake -S "$SOURCE" -B "$BUILD" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PREFIX" \
  -DCMAKE_C_COMPILER="$PREFIX/bin/x86_64-conda-linux-gnu-cc" \
  -DCMAKE_CXX_COMPILER="$PREFIX/bin/x86_64-conda-linux-gnu-c++" \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda-12.6/bin/nvcc \
  -DCMAKE_CUDA_HOST_COMPILER="$PREFIX/bin/x86_64-conda-linux-gnu-c++" \
  -DCUDAToolkit_ROOT=/usr/local/cuda-12.6 -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DPoseLib_DIR="$PREFIX/lib/cmake/PoseLib" -Dfaiss_DIR="$PREFIX/lib/cmake/faiss" \
  -DGUI_ENABLED=OFF -DOPENGL_ENABLED=OFF -DCGAL_ENABLED=OFF \
  -DIPO_ENABLED=OFF -DDOWNLOAD_ENABLED=OFF -DFETCH_POSELIB=OFF -DFETCH_FAISS=OFF
cmake --build "$BUILD" --target pipes_patchmatch_audit --parallel 4
```

在 `filter-audit/audit-1200` 和 `filter-audit/audit-1600` 为两组分别建立工作区。各自沿用原 `dense` 目录中的 `images/`、`sparse/`、`stereo/patch-match.cfg`、`stereo/depth_maps/*.photometric.bin` 和 `stereo/normal_maps/*.photometric.bin`。几何输出由诊断运行产生。运行参数为工作区及长边像素值，设置 `COLMAP_FILTER_AUDIT_DIR` 指向该跑次已创建的 `trace/` 目录。

```bash
export LD_LIBRARY_PATH="$PREFIX/lib:/usr/local/cuda-12.6/lib64:/usr/lib/wsl/lib"
COLMAP_FILTER_AUDIT_DIR="$RUN/trace" \
  "$BUILD/src/colmap/mvs/pipes_patchmatch_audit" "$RUN/dense" "$EDGE"
```

在仓库根目录用同一条评分命令评估两组。稠密相机 TXT 来自原跑次，评测脚本同时验证初始光度深度的文件摘要。

```powershell
$root = (Resolve-Path 'data/eth3d-pipes-4050').Path
$env:TMP = $env:TEMP = Join-Path $root 'tmp'
$env:OPENBLAS_NUM_THREADS = '1'
$scan = "$root/inputs/pipes_dslr_scan_eval/pipes/dslr_scan_eval"
& .\data\local-frontend\.venv\Scripts\python.exe -X utf8 -u scripts/evaluate_eth3d_filter.py `
  --reference "$scan/scan1.ply" --scan-pose "$scan/scan_alignment.mlp" `
  --input-cameras "$root/inputs/pipes_dslr_undistorted/pipes/dslr_calibration_undistorted" `
  --depth-cameras "$root/inputs/pipes_dslr_jpg/pipes/dslr_calibration_jpg" `
  --depth-dir "$root/inputs/pipes_dslr_depth/pipes/ground_truth_depth" `
  --alignment "$root/run-1200/alignment.json" `
  --baseline docs/geometry-evaluation-evidence/eth3d-pipes-4050-resolution-visibility.json `
  --patchmatch-evidence docs/geometry-evaluation-evidence/eth3d-pipes-4050-patchmatch-depth.json `
  --arm "1200=$root/filter-audit/audit-1200" --camera-arm "$root/run-1200/dense-camera-txt" `
  --arm "1600=$root/filter-audit/audit-1600" --camera-arm "$root/run-1600/dense-camera-txt" `
  --output "$root/filter-audit/paired-filter-audit.json"
```

后端 `python -X utf8 -m pytest -q --disable-warnings` 通过 219 项，包含本次用于验证规则重叠、单条放宽及实际筛选值核对的回归。前端 `npm --prefix frontend run build` 构建通过。 [筛选评分脚本](../../scripts/evaluate_eth3d_filter.py) · [回归测试](../../backend/tests/test_eth3d_filter.py)
