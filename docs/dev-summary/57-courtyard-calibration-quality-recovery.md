# 第 57 篇　Courtyard 缺面诊断与重建修复

原始演示使用 SchoolProject `1bd9407`，普通 `speed` 从 ETH3D Courtyard 的 38 张原片生成照片 GLB。玻璃、白墙和铺地大面积缺失，整场只剩分散面片。本轮在独立实验目录重新标定和重算稠密几何，并把结果部署为私有展示站的默认模型。新版恢复了多段立面、墙角和部分地面，庭院布局已可辨认，中央铺地和部分窗面仍有明显空洞。 [机器可读证据](../combined-benchmark-evidence/courtyard-calibration-quality-20261204.json)

## 逐阶段定位

```mermaid
flowchart LR
  A["同一批照片与稀疏特征轨迹"] --> B["联合校准共享镜头与位姿"]
  B --> C["重算几何深度并融合"]
  C --> D["Poisson 网格及方向感知点云支撑"]
  D --> E["照片纹理 GLB"]
  E --> F["独立扫描与同相机画面对照"]
```

1. 原版采用共享 `SIMPLE_RADIAL` 内参，拟合一个径向畸变系数，并固定主点。对同一稀疏特征轨迹重新做共享 `OPENCV` 内参和位姿优化后，经相同相似变换协议对齐，38 个相机中心相对官方标定的 RMSE 由 **8.07 cm** 降至 **1.05 cm**。仍使用双 A800、3000 px、最多 20 个源视图和光度／几何各 3 次，38 个视角的平均有效几何深度由 **34.60%** 增至 **68.92%**。仅在原 `SIMPLE_RADIAL` 模型上释放主点的相机中心 RMSE 为 7.59 cm。镜头模型和联合优化的组合产生了本轮的主要收益。
2. 原版融合点云在 5 cm 的扫描完整度为 **18.76%**，默认 trim 10 网格为 **8.75%**。同相机核对时，点云中还能辨认的部分立面在裁剪后消失。8 个视角中有 2 个的原始网格与照片 GLB 都完全空白，其余视角的两种网格投影掩膜几乎重合。原版的贴图面率约 95%，分母是导出的三角面。
3. 第 56 篇的冻结输入交叉重放中，两种 NCC 助手的 152 份深度和法向文件逐字节一致，并复现了低覆盖。指标相近可以通过提速回归，交付还需要单独检查墙面、地面及墙地连接的绝对覆盖。 [冻结输入交叉重放](56-a800-ncc-grouped-source-draws.md)

## 修复结果

所有网格按面积固定种子 43 采样 500,000 点。完整度分母为同一批 **34,453,015 个可见独立扫描点**。官方相机与扫描用于对齐、筛选试验和评分。重建输入为照片与照片求得的相机，稀疏阶段复用原跑次的匹配轨迹。

| 网格 | 5 cm 精度 | 5 cm 完整度 | 5 cm F-score |
| --- | ---: | ---: | ---: |
| 原始演示 | 76.57% | 8.75% | 15.70% |
| 上轮固定点云筛面 | 68.33% | 15.87% | 25.76% |
| 重新标定并走生产网格配方 | 86.80% | 43.07% | 57.57% |
| 重新标定后 trim 8 加方向感知支撑筛面 | **82.62%** | **63.31%** | **71.68%** |

相机校准后直接降低到 trim 8 的 5 cm 完整度为 59.51%，精度仅 62.31%。引入方向感知点云支撑后，网格保留新墙面和地面，同时过滤一部分缺乏支撑的三角面。相较重新标定后走生产网格配方，最终方案增加 20.24 个百分点的 5 cm 完整度，降低 4.18 个百分点的精度。2 cm 和 10 cm 指标也保留在证据文件中。

第 16 个固定视角的中央铺地，在上轮和最终模型中的 5 cm 命中率分别为 **0.15% 和 32.09%**。同视角预先圈定的白墙条带，命中率由 **0% 增至 72.22%**。这些百分比只针对指定图像区域内的有效扫描射线。 [逐区域命中数与口径](../combined-benchmark-evidence/courtyard-calibration-quality-20261204.json)

## 复现入口

从原版 Worker 保留的稀疏模型和照片目录开始。新目录承载中间结果与模型。下面是与本轮对应的 Linux 命令，调用 COLMAP 3.13.0 以及项目内已有的 [NCC](../../scripts/build_colmap_ncc_pair.sh) 和 [Poisson 辅助程序](../../scripts/build_colmap_poisson_helper.sh)。

```bash
python scripts/refine_shared_opencv.py --colmap-bin "$COLMAP_BIN" \
  --input "$original_sparse" --output "$work/refined-sparse"
"$COLMAP_BIN" image_undistorter --image_path "$original_photos" \
  --input_path "$work/refined-sparse" --output_path "$work/dense" --output_type COLMAP
"$COLMAP_NCC_PAIR_BIN" reconstruct "$work/dense" "0,1" 3000
"$COLMAP_BIN" stereo_fusion --workspace_path "$work/dense" \
  --workspace_format COLMAP --input_type geometric --output_path "$work/fused.ply" \
  --StereoFusion.max_image_size 3000 --StereoFusion.min_num_pixels 5 --StereoFusion.num_threads 16
```

按 [Worker 的离群点裁剪](../../backend/app/reconstruction/pipeline.py) 保留融合点云，并将实际参与 Poisson 的文件路径记为 `filtered_cloud`。本轮该裁剪移除了少量远距离点。保留同一密度网格可分出常规 trim 10 和试验 trim 8。

```bash
"$COLMAP_POISSON_HELPER_BIN" reconstruct --in "$filtered_cloud" --out "$work/density.ply" \
  --pointWeight 1.000000 --depth 10 --color 32.000000 --threads 4 --density
"$COLMAP_POISSON_HELPER_BIN" trim --in "$work/density.ply" --out "$work/trim8.ply" --trim 8
python scripts/point_supported_mesh.py --cloud "$filtered_cloud" --mesh "$work/trim8.ply" \
  --output "$work/mesh.ply" --normal-weight 3 --radius-factor 2.65
```

按 [照片贴图实现](../../backend/app/reconstruction/texturer.py) 使用 COLMAP 4.2.1 CPU texturer、8 个线程、0.125 起始纹理比例和 4 px 图集边界。正立方向由重新标定的稀疏相机估计。沿用 [照片 GLB 导出](../../backend/app/reconstruction/photo_export.py) 的纹理与坐标处理。三个版本的网页下载均与各自 GLB 的 SHA-256 一致，桌面与手机宽度均验证了默认模型载入和同视角切换。

使用仓库脚本在真实 Courtyard 稀疏输入上重跑 COLMAP 3.13.0，导出的相机、已注册图像、稀疏点、相机组和帧文件共 5 个均与已评分的中间结果逐字节一致。后端执行 `python -m pytest -q`，通过 269 项测试。

## 交付边界

本轮交付范围为 Courtyard 私有展示和独立可复现的相机优化脚本。展示站源代码使用独立版本号，产物的 SHA-256、几何分数、固定视角和发布时间边界见证据文件。默认 Worker 的启用验收仍需覆盖另一组具备独立参考的照片，以及多相机、变焦等输入。中央铺地、反光窗面和部分白墙仍需提高真实几何覆盖。

后续 Worker 集成和第二组照片的实测记录见[第 58 篇](58-adaptive-camera-and-mesh-quality.md)。
