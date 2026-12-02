# 第 45 篇　A800 上的 PatchMatch 参考双边权重缓存

## 问题和实验范围

本轮验证在双边加权归一化互相关（NCC）中复用参考窗口权重，能否在光度、几何各 3 次迭代的条件下缩短稠密估深。项目基线为 `main` 的 `234a20ec8be367e7ea7171d0089197aec3997f7c`，主引擎为 conda-forge `colmap=3.13.0=cuda_129h1e19e12_4`。在学校集群已有的 A800 80 GB PCIe 上，以普通用户权限在独立路径执行。

对于参考图像中心像素 $p$ 和同一窗口内的像素 $q$，权重为

$$
w(p,q)=\exp\!\left(-\frac{\|p-q\|^2}{2\sigma_s^2}
                     -\frac{(I_r(p)-I_r(q))^2}{2\sigma_c^2}\right).
$$

同一个参考像素的候选深度、法向和源视图变化时，参考图像 $I_r$ 与窗口相对坐标固定。COLMAP 在每次候选 NCC 计算中生成这些权重。原型在扫掠每个参考像素时计算一次，并让后续候选复用。存储按窗口样本和 warp lane 排列，每个 lane 写入和读取自身列。候选的源图像采样、权重累加顺序、随机状态、筛选条件和迭代次数遵循基线。另编译三行缓存，保留 33 项等精度参考权重，其余样本沿用原计算。原型仅启用于半径 5、步长 1 的扫掠核，初始成本核和其他窗口沿用上游实现。[COLMAP v3.13.0 源码](https://github.com/colmap/colmap/blob/3.13.0/src/colmap/mvs/patch_match_cuda.cu)

## 输入和对照口径

沿用 Bridge C01 的 100 张照片和 Courtyard 的 38 张照片的去畸变工作区，最大边均为 3000 px。工作区给每个参考图最多使用 20 张自动选定的源图。代表视角为 Bridge 的 `img_0041_DSC_1220.jpg` 和 Courtyard 的 `img_0005_DSC_0291.jpg`。单视角回放用同一批冻结的相邻视角光度深度和法向图，同时重新计算目标视角的光度和几何输出。几何滤波至少需要 2 个一致源视角，沿用项目生产参数。

通过私有 COLMAP 控制器执行两个版本。CPU 控制器和相关静态库来自集群安装包。CUDA 代码取自该包构建配方中的公开源码归档，SHA-256 为 `98a8f8cf6358774be223239a9b034cc9d55bf66c43f54fc6ddea9128a1ee197a`。两臂用 NVIDIA CUDA 12.9.86、GCC 11 和 `-arch=sm_80 --use_fast_math` 编译。提供驱动 570.195.03 的 A800 在实际运行中执行 `sm_80` 二进制。[NVIDIA CUDA 12.9 Update 1 发行说明](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-toolkit-release-notes/index.html)

光度和几何输出分别对深度图与法向图做 SHA-256 校验，有效掩膜按有限正深度统计。无分析器墙钟包含控制器初始化、图像和映射读取、两阶段估深以及输出写入。扫掠时间取 COLMAP 内置 CUDA Events，包含每次扫掠及其后续设备操作。Nsight Systems 单独回放时提取扫掠核时间，并用 `nvidia-smi` 按 1 秒采样板卡显存、频率和利用率。理论驻留上限由 CUDA Driver API 根据实际 cubin 查询。系统未授予硬件性能计数器访问权限，该项未采集。[CUDA Events API](https://docs.nvidia.com/cuda/cuda-runtime-api/cuda_runtime_api/group__CUDART__EVENT.html) · [CUDA Occupancy API](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__OCCUPANCY.html)

## 生产基线校准

完整精度默认编译的 CUDA 12.8 和 12.9 对照分别在 Courtyard 首次光度扫掠用时 20.3833 秒和 20.3846 秒。两个试跑在确认差距后停止，均排除出正式 A/B。对照包对应的 `sm_80` 光度扫掠核包含 3,464 条机器指令。加入 `--use_fast_math` 后，逐条检查该扫掠核的指令及机器码均一致。另外验证了同一窗口的初始成本核和三种扫掠变体，五个核均与生产包匹配。网络制品的下载、校验和编译全部在用户工作区内进行。

启用相符的编译口径后，Courtyard 校准中生产包的扫掠累计 34.604 秒，重编版本 34.711 秒，相差 0.31%。两个版本输出的两张深度图和两张法向图逐字节一致。

## A/B 结果

每个场景、每种缓存方案各有两对计时。每对都固定同一张 A800。全窗口配对在 GPU 0 完成，其中 Courtyard 第二对反转运行顺序。三行配对在 GPU 1 完成，两场景均反转第二对顺序。部分配对时两张卡各运行本实验的一个进程，CPU 和磁盘环境由集群共享。两卡忙时的采样中位 SM 频率均为 1410 MHz。表中秒数为各臂的中位数，相对变化为每对百分比的中位数，括号给出两对的范围。

| 场景 | 缓存 | 基线 → 原型墙钟（s） | 墙钟增幅 | 基线 → 原型扫掠 Events（s） | 扫掠增幅 |
| --- | --- | ---: | ---: | ---: | ---: |
| Bridge | 全窗口 | 54.43 → 59.36 | 9.06%（8.03%–10.09%） | 35.79 → 40.47 | 13.08%（13.03%–13.13%） |
| Courtyard | 全窗口 | 53.22 → 58.10 | 9.17%（8.82%–9.52%） | 34.71 → 39.54 | 13.91%（13.47%–14.35%） |
| Bridge | 三行 | 53.65 → 90.58 | 68.84%（68.76%–68.92%） | 35.73 → 72.07 | 101.69%（101.49%–101.90%） |
| Courtyard | 三行 | 52.37 → 88.07 | 68.17%（68.01%–68.33%） | 34.48 → 69.87 | 102.65%（102.65%–102.65%） |

全窗口版的 16 次逐文件比较全部通过。两场景的单图几何有效像素分别为 4,054,824 和 2,973,357，两臂的有效掩膜逐像素一致。全窗口版的减速在几何阶段更大，Bridge 和 Courtyard 的几何扫掠累计时间分别增加 17.94% 和 19.54%，光度分别增加 5.66% 和 5.57%。

三行版的两轮重复均出现相同的差异统计。Bridge 有 306,002／5,868,000（5.21%）个像素的几何有效性改变，Courtyard 有 349,580／5,829,000（6.00%）个。Courtyard 的几何有效像素总数只减少 170，掩膜位置变化更多。共同有效像素的深度绝对差 P95 分别为 0.01569 和 0.01336，单位为各自的重建场景单位。两场景的光度与几何深度、法向哈希均发生变化。已确认三种可执行文件的初始成本核机器码一致，筛选差异从扫掠相关改动引入，具体数值路径尚未定位。

## 资源和减速归因

| Courtyard 单独跟踪 | 基线 | 全窗口 | 三行 |
| --- | ---: | ---: | ---: |
| 扫掠核累计（24 次，s） | 34.120 | 39.083 | 69.539 |
| 扫掠占全部 CUDA 内核累计时间 | 97.36% | 97.69% | 98.68% |
| CUDA 内存传输累计（s） | 0.119 | 0.124 | 0.116 |
| 每线程块静态共享内存（字节） | 4,224 | 19,712 | 8,448 |
| 单 SM 理论最大驻留线程块 | 16 | 8 | 16 |

全窗口增加约 4.96 秒扫掠核时间，记录的传输时间差约 5 毫秒。三行方案记录到同样的驻留上限，并且扫掠核累计延长约 35.42 秒。静态驻留上限可解释全窗口方案的部分风险。共享内存访问、额外索引和指令调度各自贡献多少，本轮指标无法拆分。1 秒采样中的整卡显存峰值为 3,039–3,377 MiB，进程峰值 RSS 约为 4.49–4.65 GiB。整卡显存与共享内存分属不同资源口径。

两种原型均在代表视角的估深对照中减速。保留生产 PatchMatch，原型留作离线记录。本轮实验范围限于使用冻结源图的两个固定参考视角，未执行全场景融合、网格评分或 Worker 冷跑。后续若继续优化 NCC，可先把同一源视图的两个候选逐样本并行累加，让参考权重保留在寄存器中。每个候选保留原累加顺序，先在本轮相同输入上要求输出逐字节一致，以及两场景估深墙钟至少节省 5%。通过后再跑 Courtyard 全图并核对独立扫描。

## 复现与证据位置

集群实验工作区为 `/data/home/2024090904028/reconstration/a800-refinement-20261202/ncc-cache`。进入该目录后可以重建私有可执行文件和运行回放。运行目录采用新生成的独立目录。已完整记录的同标签任务会复用其 JSON 工件。

```bash
python3 fetch_cuda129.py
python3 make_variant.py build/colmap-3.13.0/src/colmap/mvs/patch_match_cuda.cu build/patch_match_cache.cu
python3 make_compact.py
for variant in control cached compact; do
    bash build.sh "$variant"
    bash link.sh "$variant"
done

../../3d-reconstruction-system/backend/.venv/bin/python benchmark.py smoke --gpu 0
../../3d-reconstruction-system/backend/.venv/bin/python benchmark.py repeat --candidate cached --pairs 1 --gpu 0
../../3d-reconstruction-system/backend/.venv/bin/python benchmark.py repeat --candidate compact --pairs 2 --gpu 1
../../3d-reconstruction-system/backend/.venv/bin/python benchmark.py trace --candidate cached --gpu 0
../../3d-reconstruction-system/backend/.venv/bin/python benchmark.py trace --candidate compact --gpu 0
python3 summarize.py
```

- `input-manifest.json` 记录去畸变照片、相机模型、两份配置及冻结光度图的 SHA-256。
- `reference-weights.patch` 与 `reference-weights-compact.patch` 提供原型源代码差异。`build-checksums.txt` 记录二进制、归档和补丁的 SHA-256。
- `logs/` 包含逐跑 COLMAP 日志、CUDA Events、GPU 采样、编译器资源报告和 Nsight 导出 CSV。`*-comparisons.json` 包含逐配对计时与地图校验。每次运行记录 JSON 含重放命令和工作区路径。
- 原生深度和法向图位于 `/tmp/a800-refinement-20261202/reference-weight-cache/`。Nsight 的 `.nsys-rep` 与 SQLite 副本已保存在实验工作区的 `profiles/`。图片、原始大型工件和集群运行配置保存在实验环境。
- 核心数字的归档副本见 [对照证据 JSON](../combined-benchmark-evidence/a800-reference-weight-cache.json)。
