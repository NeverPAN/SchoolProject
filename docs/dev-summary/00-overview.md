# 图片三维重建系统 · 开发总结 0：总览与索引

> 本系列按开发历程保存链路、测试、提速、版本和局部更新记录。跨主题查阅见[文档目录](../目录.md)，答辩主线见[项目总览](../项目总览.md)。
> 原始需求：[开发指南](../../DEVELOPMENT_GUIDE.md)（课程原件在仓库外 `../Project_reco/图片三维重建系统_综设开发指南.md`）。

## 系列目录

| 篇 | 内容 |
| --- | --- |
| [0. 总览与索引](00-overview.md) | 本文：架构总图、时间线、成果指标 |
| [1. 第一阶段：全链路搭建](01-phase1-pipeline.md) | 架构落地、真实 COLMAP 端到端、显示修复 |
| [2. 第二阶段：可靠性·贴图·正式验收](02-phase2-reliability-acceptance.md) | 在线照片贴图、故障演练、100 张原片浏览器验收、部署 |
| [3. 质量修复轮：空洞诊断与修复](03-quality-round.md) | 同视角诊断 → 2000px 稠密 → depth10 网格 → 前后对比 |
| [4. 经验、测试体系与文档规范](04-lessons-and-doc-policy.md) | 问题→方案目录、指标陷阱、今后的文档约定 |
| [5. 计划对照：已完成与未完成](05-plan-status.md) | 指南阶段 0–9、P0/P1/P2、实验矩阵 E1–E6 逐项对照与建议 |
| [6. 优化前基线指标](06-baseline-metrics.md) | 速度/质量/GPU 口径固化（对照基准） |
| [7. 质量方案调研](07-related-work.md) | 文献综述与选型（经典调参/前馈 MVS/高斯泼溅） |
| [8. 阶段 6 结果](08-optimization-results.md) | 双 GPU 1.99×、3000px 质量提升、point_weight/Delaunay 对照 |
| [9. 阶段 7 补全](09-append-photo-versioning.md) | 追加照片→版本更新链与 E6 实验 |
| [10. 阶段 8](10-local-reconstruction-feasibility.md) | 区域选择原型、区域级可行性实验与诚实结论 |
| [11. GPU 与分辨率实验报告](11-gpu-resolution-benchmark.md) | 两套数据的单卡/双卡与 2000/3000 px 矩阵、逐阶段耗时、资源与统一口径质量复测 |
| [建议补测](建议补测.md) | 补测优先级、代码与数据版本选取、配置、记录模板及最终验收清单 |
| [12. 前沿重建调研](12-reconstruction-frontier.md) | 速度方向、学习型重建和不可观测表面补全的限制 |
| [13. 质量与速度优化轮](13-quality-speed-optimization-results.md) | 贴图重试、融合线程、PatchMatch 迭代短实验；不达标不切换 18082 |
| [阶段 9：用户手册](../user-manual.md) · [课程报告框架](../course-report-outline.md) | 图文操作、E1–E8 证据与答辩交付清单 |
| [版本管理与优化实验验收](../版本管理.md) | 实验编号、父版本、模型对照和独立服务 |
| [14. Bridge 完整冷跑](14-combined-cold-run.md) | 将短测的三项改动放入同一候选，完整照片贴图 GLB 对照 |
| [15. Bridge 顶部缺面排查](15-bridge-roof-audit.md) | 相机高度、深度图、固定点云裁剪对照及 R01 网格 |
| [16. 阶段整理报告](16-stage-review.md) | 阶段 0–9、优化结果、待办优先级与可填写的验收记录 |
| [答辩演示流程](../答辩演示流程.md) | Bridge 的完整迭代链、演示入口和离线备用 |
| [17. Bridge 局部重建实验](17-bridge-local-fusion.md) | R01/#24 父版、真实新照、局部点云融合和剩余验收 |
| [18. #24 局部操作与任务证据](18-local-platform-review.md) | 独立平台入口、可追溯任务详情、真实提取和点云验收 |
| [20. 集成系统迭代](20-integrated-system.md) | 任意照片集的冻结配置、通用局部更新与网格补丁 |
| [19. 查看器与 #28 复验](19-viewer-and-platform-holdout.md) | 父版定位、元数据回归及 固定共同射线的留出深度对照 |
| [21. 前端工作台与本地验收](21-local-frontend-workflow.md) | 界面审查、自动质检与任务状态修复、独立 Mock 启动、浏览器验收与 Windows 临时目录复测。 |
| [22. 多视角重建研究报告](22-reconstruction-methods-and-evidence.md) | 基于 GitHub main 的方案与效果索引、数学推导、双 A800 验证、局部更新和复现附录。 |
| [23. 网格质量判定修复](23-mesh-quality-gates.md) | 顶部支撑防退步、零接地样本拒绝发布、Windows 本地回归。 |
| [24. Worker 配置冻结与网格诊断恢复](24-frozen-worker-and-mesh-resume.md) | 冻结 GPU 与工具身份、恢复网格候选诊断和顶部告警、Windows Worker 回归。 |
| [25. 独立几何质量评测](25-independent-geometry-evaluation.md) | 固定坐标下的精度、完整度和 F-score，合成真值、采样复测与本地参考核查。 |
| [26. RTX 4050 和 ETH3D Pipes 扫描对照](26-eth3d-pipes-4050.md) | 14 张真实照片、CUDA 稠密重建、相机对齐与独立激光扫描评分。 |
| [27. Pipes 可见区域完整度](27-eth3d-pipes-visible-coverage.md) | 同一重建的画面外、单视角、多视角可见与不确定缺失分解。 |
| [28. Pipes 稠密分辨率对照](28-eth3d-pipes-resolution-ablation.md) | 同一照片与稀疏模型，1200／1600 px 的可见区质量、耗时与显存。 |
| [29. Pipes 可见区逐阶段诊断](29-eth3d-pipes-stage-coverage.md) | 同一可见扫描区内几何深度、融合点云和 Poisson 网格的覆盖变化及双向距离误差。 |
| [30. Pipes 光度与几何深度对照](30-eth3d-pipes-patchmatch-depth-comparison.md) | 在固定可见扫描区对比光度和几何估深，量化初始缺口与输出掩膜的覆盖影响。 |
| [31. Pipes 几何筛选逐规则归因](31-eth3d-pipes-patchmatch-filter-rules.md) | 同一次几何估深的筛选前后深度、逐源视角拒绝标记及单规则放宽的覆盖和误差。 |
| [32. Pipes 支持视角门槛的点云与网格对照](32-eth3d-pipes-support-fusion-mesh.md) | 固定深度与法向候选，追踪一致源视角门槛 2→1 的覆盖与误差在融合和网格阶段的变化。 |
| [33. Pipes 网格精度退化定位与修复](33-eth3d-pipes-mesh-precision.md) | 固定融合点云拆分 Poisson 拟合与裁剪误差，验证基于点云支撑的高精度网格。 |
| [34. Pipes 网格低开销精度调优](34-eth3d-pipes-fast-mesh-refinement.md) | 固定 Poisson 网格，引入方向感知支撑并配对记录精度、覆盖和耗时。 |
| [35. Pipes 单 A800 复跑与网格同源对照](35-eth3d-pipes-a800-reproduction.md) | 14 张同源照片与 1600 px 四阶段计时，同次几何估深门槛配对、独立扫描评分和筛选重复计时。 |
| [36. Pipes 单 A800 上的 main 对照](36-eth3d-pipes-a800-main-comparison.md) | 固定照片与稀疏模型，对比 main `standard` 与新版离线配置的质量和运行代价。 |
| [37. Bridge C01 双 A800 main 对照](37-bridge-a800-c01-main-vs-offline.md) | 历史原规格双 A800、100 张、3000 px 全链冷跑，实测网格退化及固定输入的离群裁剪复核。 |
| [38. Bridge 半径对照与 Courtyard 独立扫描](38-bridge-radius-courtyard-validation.md) | 固定几何半径扫描、双 A800 Bridge 冷跑、Courtyard 完整跑与共用官方相机的独立评分。 |
| [39 双 A800 照片朝向并行](39-a800-overlapped-photo-upright.md) | 双场景 Worker 冷跑、固定输入的产物验证、Poisson 深度对照及合入前后的发布验证。 |
| [40 三维重建优先改进与实验计划](40-priority-reconstruction-experiments.md) | v1.7 评议核对与六项单因素试验的输入、时间预算和验收门槛。 |
| [41 A800 主链逐项实验](41-a800-sequential-mesh-experiments.md) | 绝对无支撑面积、单因素融合、同库 Poisson 双档复用及验收结果。 |
| [42 双 A800 冷跑与 Poisson 发布修复](42-a800-worker-cold-validation-and-poisson-repair.md) | 五对 Bridge、三对 Courtyard，固定工件交叉归因与真实故障发布恢复。 |
| [43 双 A800 提速组合展示复核](43-a800-display-acceptance.md) | 一轮双场景冷跑、固定相机照片 GLB 对照与发布验收。 |
| [44 A800 几何 PatchMatch 迭代复核](44-a800-geometric-patchmatch-iterations.md) | 固定光度输入的几何提速、桌面缺口与 CUDA 剖析。 |
| [45 A800 参考双边权重缓存](45-a800-patchmatch-reference-weight-cache.md) | 光度与几何各三次的固定输入 A/B，核对产物并记录扫掠内核时间和线程块驻留上限。 |
| [46 双 A800 快速预览](46-a800-speed-preview-cold.md) | 3/2 可选档完整 Worker 冷跑、成品显示、独立扫描与授权下载。 |
| [47 A800 源视图与局部更新验证](47-a800-source-budget-and-local-validation.md) | 3000 px 源视图预算、D2 补拍选图、D3 接缝诊断与 NCC 寄存器配对。 |
| [48 A800 NCC 成品验证](48-a800-ncc-product-validation.md) | Courtyard 全图双 A800 重放缩短 20.87%，5 cm 网格 F-score 下降 0.028 个百分点。 |
| [49 A800 NCC 合入验证](49-a800-ncc-worker-candidate.md) | Bridge 成品重放缩短 11.03%，正常 Worker 的取消、恢复、下载与原生回退。 |
| [54 COLMAP Mapper CPU 配额调优](54-colmap-mapper-thread-limit.md) | 两场景固定匹配和 Courtyard 3000 px Worker 冷跑，附独立扫描、可见差异和下载验收。 |
| [56 PatchMatch 重复源图的 NCC 复用](56-a800-ncc-grouped-source-draws.md) | Courtyard 全图估深节省 21.07%，Worker 整链节省 15.22%，附固定输入和冷跑交叉复核。 |
| [57 Courtyard 缺面诊断与修复](57-courtyard-calibration-quality-recovery.md) | 相机重标定与方向感知筛面，独立扫描、同相机对照、私有展示及复现命令。 |
| [58 Worker 自适应相机和网格质量](58-adaptive-camera-and-mesh-quality.md) | 稀疏子模型择优、留出轨迹校验相机、低覆盖融合与网格恢复、跨场景冷跑。 |

## 架构总图

```mermaid
flowchart LR
    subgraph 前端["前端 Vue 3 + TS + Vite"]
        UI["Element Plus 页面<br/>项目/图片/任务/模型"]
        V3["Three.js 查看器<br/>PLYLoader · GLTFLoader · OrbitControls"]
    end
    subgraph 后端["后端 FastAPI（/api/v1）"]
        API["REST API + JWT 认证<br/>项目/图片/任务/模型"]
        SVC["服务层<br/>job_service · model_service"]
        DB[("SQLite WAL<br/>（本地盘，Alembic 迁移）")]
        STORE[("DATA_DIR 持久存储<br/>users/{u}/projects/{p}/...")]
    end
    subgraph Worker["RQ Worker（独立进程）"]
        PIPE["PipelineContext<br/>阶段状态机 + 检查点"]
        AD["COLMAP 适配器<br/>参数数组调用，版本探测"]
        TEX["贴图器 COLMAP 4.2.1 CPU<br/>（独立二进制，可降级）"]
    end
    RQ[(Redis 队列)]
    COLMAP["CUDA COLMAP 3.13<br/>SfM → MVS → 融合 → Poisson"]

    UI --> API --> SVC --> DB
    SVC --> STORE
    SVC --> RQ --> PIPE
    PIPE --> AD --> COLMAP
    PIPE --> TEX
    UI --> V3
    V3 -->|下载 GLB/PLY| API
```

## 任务生命周期

```mermaid
sequenceDiagram
    participant U as 浏览器
    participant A as FastAPI
    participant R as Redis/RQ
    participant W as Worker
    U->>A: 批量上传（≤12/批，字节加权进度，可单文件重试）
    U->>A: 提交任务（preset/matcher/dense/mesh）
    A->>R: 入队（同项目并发任务 409 拒绝）
    R->>W: 领取任务（执行锁，防重复）
    loop 每个阶段
        W->>W: 检查点校验（SHA-256 绑定输入/参数/上游）→ 有效则跳过
        W->>W: 执行 COLMAP 子命令（进程组，~1s 轮询取消）
        W->>A: 阶段事件 + 进度 + 日志
    end
    W->>A: 发布（模型+版本+任务成功，同一事务）+ job_manifest.json
    U->>A: 查看（Three.js）/ 下载（SHA-256 校验）
```

## 时间线与成果

| 阶段 | 主要成果 | 关键指标 |
| --- | --- | --- |
| 第一阶段（commit `0bd41d5` → `5d2c352`） | 全链路：上传→质量检查→重建→查看/下载；断点恢复；取消 | 40 张真实照片 390 万点 / 98,129 面；128 张跑通到融合；后端 50 项测试；GUI 实测 10/10 |
| 显示修复（第一阶段尾） | GLB 法线/双面/线性顶点色；离线照片贴图演示 #6 | 86,380/98,129 面有贴图，图集 8192×3016，建筑正立 |
| 第二阶段（`e9912b8` 主体） | 在线贴图、检查点 SHA-256、故障演练、正式规模验收、部署固化 | 100 张 920MB 原片浏览器全链路 46m16s；贴图面覆盖 98.89%；后端 73 项测试 |
| 质量修复轮 | 空洞根因诊断；2000px 稠密 + depth10 网格；新模型 #29/#34 | 点云 2.0–2.68M；Bridge 支撑面积 65.7%→74.3%；South 网格覆盖 23.8%→~66% 且 99.3% 有点支撑 |

## 硬件与环境

- A800 80GB ×2 / 56 核 / 1TB 内存 / Docker 容器（Ubuntu，内核 4.18）
- COLMAP 3.13.0（conda，CUDA）做重建；COLMAP 4.2.1（conda，CPU）做贴图——独立二进制，互不干扰
- 数据库与 scratch 用本地盘（NFS 上 SQLite 锁会失速；容器 `/dev/shm` 仅 8KB 排除了 PostgreSQL initdb）
- 访问：集群无公网入口，SSH 隧道/VS Code 端口转发（[访问指南](../access-guide.md)）；不开放公网端口

## 原始产物索引（运行数据不入 Git，见 `.gitignore`）

| 路径 | 内容 |
| --- | --- |
| `docs/phase2-evidence/` | 正式验收日志、任务 JSON、截图、SHA-256 清单 |
| `data/phase2-hole-diagnosis/` | 缺面诊断 JSON、对比条带图、参数 sweep |
| `data/phase2-quality-round/` | 源相机前后对比渲染、总图 |
| `data/quality-check/` | 浏览器实测结果 JSON 与截图 |
| `data/phase2-bridge/` | 离线模型样例 + SHA256SUMS |
