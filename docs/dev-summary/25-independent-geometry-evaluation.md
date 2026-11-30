# 第 25 篇　独立几何质量评测与合成真值验证

本轮在 Windows 本地搭建了[研究报告第 7.2 节](22-reconstruction-methods-and-evidence.md#72-p1-建立独立质量评价并缩小因果不确定性)的独立几何评测。评测通过文件运行，读取预测和参考几何，输出可复算的 JSON。运行只使用 CPU 和项目已有的 Python 依赖。

## 评测方法

设对齐后的预测样本为 $P$，独立参考样本为 $G$。$d(x,S)$ 为样本 $x$ 到集合 $S$ 的最小欧氏距离。对预先选定的正距离阈值 $\epsilon$，计算

$$
A_\epsilon = \frac{\#\{p \in P : d(p,G) \leq \epsilon\}}{|P|},\qquad
C_\epsilon = \frac{\#\{g \in G : d(g,P) \leq \epsilon\}}{|G|},\qquad
F_\epsilon = \frac{2 A_\epsilon C_\epsilon}{A_\epsilon + C_\epsilon}.
$$

- **精度 $A$** 是预测几何落在参考容差内的比例。**完整度 $C$** 是参考几何被预测覆盖的比例。**F-score** 为两者的调和平均，二者均为零时取零。报告同时保存两个方向的分子、分母和距离均值、中位数、P95。
- 三角网格按面面积比例选取三角形，并在面内均匀采样。参考使用种子 `seed`，所有预测使用独立的 `seed+1`。点云使用文件内的全部点，分数以点数为分母，对点密度敏感。读取 GLB 时先应用场景节点变换。
- 依靠共同坐标或来自独立标定的固定相似变换 $S(x)=sRx+t$。同一命令的全部候选使用同一个变换。若提供共享轴对齐区域，先将预测变换到参考坐标，再按同一范围筛选两边样本，距离仅在保留样本之间计算。空区域报错。
- 可复算元数据包括输入 SHA-256、软件版本、采样数和种子、单位、阈值、变换矩阵及评测区域。命令支持 PLY、GLB、OBJ、STL 中可读取的纯网格或纯点云。

采样点间最近距离是连续表面距离的离散近似。在同一目标表面上，有限采样会使某些距离偏大。真实评测需按参考精度预先定阈值，并检查增加采样数后分数是否稳定。真实参考若仅覆盖一部分场景，要先规定有效区域和边界处理。当前实现可以使用公共三维盒裁选区域，尚无相机可见性、遮挡或扫描缺测掩膜。指标定义参考 ETH3D，输出采用本文的本地采样协议。 [ETH3D 指标定义](https://www.eth3d.net/high_res_multi_view?set=training)

## 合成真值与实测

参考几何由两块相互分离、面积各为 1 m² 的平面组成。两块分别用 2 和 8 个三角形表示。额外平面同为 1 m²，由 32 个三角形表示。各平面间距大于全部评测阈值。整体偏移用例沿法向平移 0.10 m。解析值以连续表面的精确面积和距离计算。

下表为每个网格采样 **200,000 点**，参考种子 42、预测种子 43，阈值 **0.02 m** 的结果。表中三元组顺序为精度、完整度、F-score。

| 预测几何 | 解析值 | 实测值 | 双向阈内计数，预测→参考 / 参考→预测 |
| --- | --- | --- | --- |
| 完全一致 | 100% / 100% / 100% | 100% / 100% / 100% | 200,000 / 200,000 |
| 缺一块 | 100% / 50% / 66.67% | 100% / 49.99% / 66.65% | 200,000 / 99,972 |
| 多一块 | 66.67% / 100% / 80% | 66.74% / 100% / 80.05% | 133,482 / 200,000 |
| 缺一块且多一块 | 50% / 50% / 50% | 50.00% / 49.99% / 50.00% | 100,009 / 99,972 |
| 整体偏移 0.10 m | 0% / 0% / 0% | 0% / 0% / 0% | 0 / 0 |

阈值 **0.05 m** 时，上表五组分数保持一致。阈值增至 **0.12 m** 后，整体偏移组的三项分数均为 100%。该组预测到参考的中位采样距离为 0.100011 m。与 50,000 点的复测相比，五组、三个阈值下三项分数的最大差为 **0.358 个百分点**。固定 200,000 点与同一组输入重跑，两份 JSON 的 SHA-256 一致。 [200,000 点实测](../geometry-evaluation-evidence/synthetic-quality-200000.json) · [50,000 点实测](../geometry-evaluation-evidence/synthetic-quality-50000.json)

## 现有模型与本地参考

已检查当前仓库的模型与参考文件、`data/`、`sample-data/`、同级 South 照片目录及相关项目资料目录。找到的 South 数据是原片和留出照片，本地服务发布清单记录为 Mock。归档中的投影与留出深度结果可研究图像一致性。ETH3D 官方下载页将项目所用的 Bridge 场景列为测试数据，未在该条目提供扫描真值下载。本轮没有找到同场景的真实模型、独立参考几何和共同坐标这三者齐备的本地配对，因此真实模型的精度、完整度和 F-score 暂空。未访问学校集群。 [ETH3D 数据下载](https://www.eth3d.net/datasets) · [历史留出评测](19-viewer-and-platform-holdout.md)

## 复现

从仓库根目录使用已安装项目依赖的 Python 执行。下面的评测命令可传入多个 `--prediction 标签=路径`。对母子模型使用同一参考、阈值、区域与对齐变换。需要对齐时，将 `--already-aligned` 改为 `--alignment 路径.json`，文件内容为预测到参考的 4×4 矩阵。

```powershell
$fixture = 'data/geometry-evaluation/synthetic'
python -X utf8 scripts/generate_geometry_truth_fixture.py --out $fixture
$predictions = foreach ($case in 'perfect','missing','extra','mixed','shifted') {
    '--prediction'
    "$case=$fixture/$case.ply"
}
python -X utf8 scripts/evaluate_geometry.py --reference "$fixture/reference.ply" `
    --reference-id synthetic-two-unit-panels-v1 --unit m --already-aligned `
    --threshold 0.02 --threshold 0.05 --threshold 0.12 --samples 200000 --seed 42 `
    @predictions --output data/geometry-evaluation/synthetic-quality.json
```

回归测试覆盖面积权重、缺面与外插、阈值边界、共用相似变换、共用区域、GLB 节点位置，以及拒绝反射和非等比缩放。在 `backend/` 运行 `python -X utf8 -m pytest -q --disable-warnings`，**208 项通过**。
