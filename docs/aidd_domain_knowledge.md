# EGFR 小分子药物研发（AIDD）领域知识

本文件用于灌入 WeKnora 知识库，供"药物研发助手"Agent 检索问答。内容覆盖 EGFR 靶点、smol-pipeline 各阶段含义、以及各项指标的解读。

## EGFR 靶点简介

EGFR（表皮生长因子受体，Epidermal Growth Factor Receptor）是一种受体酪氨酸激酶，其异常激活与非小细胞肺癌等多种肿瘤相关，是重要的抗肿瘤药物靶点。小分子抑制剂通过结合 EGFR 激酶结构域的 ATP 口袋来抑制其活性。本流水线的目标就是围绕 EGFR 优化小分子先导化合物。

## smol-pipeline 流水线阶段

流水线从一批种子分子（SMILES）出发，经过生成、过滤、对接、分子动力学层层筛选，最终得到少数稳定结合 EGFR 的候选分子。

- Stage 1 · MolMIM 变体生成：用 NVIDIA MolMIM NIM 为每个种子分子生成大量结构变体，扩大化学空间。产物 generated_variants.csv。
- Stage 2 · RDKit 过滤 + Butina 聚类：按类药性质（Lipinski、分子量、logP、TPSA、可旋转键、SA score、QED）过滤，再用 Butina 聚类去除结构冗余，保留代表分子。产物 filtered_candidates.csv。这是纯 Python 阶段。
- Stage 3 · DiffDock 首轮对接：用 DiffDock NIM 把候选分子对接到 EGFR 受体，得到结合姿态与打分。产物 diffdock_scored.csv。
- Stage 4 · DiffDock 重跑低分分子：对首轮得分较差的分子增加采样姿态数重跑，并保存 JSON。产物 diffdock_rescored.csv。
- Stage 5 · AutoDock Vina 对接：用物理打分方法 Vina 复核对接结果，作为交叉验证。产物 vina_results_summary.csv。
- Stage 6 · MD 候选筛选：按 Vina 分数阈值挑选进入分子动力学模拟的分子（默认 Vina score ≤ -8.0，取前 30）。
- Stage 7 · GROMACS 脚本生成：为入选分子生成 NVT/NPT/生产运行的 GROMACS 脚本。
- Stage 8 · MD 结果分析：用 MDAnalysis 分析 MD 轨迹的 RMSD，判定结合稳定性。产物 md_analysis_summary.csv。

## 指标解读

### 成药性 / 类药性质
- 分子量 MW：类药分子通常不超过 500 Da。
- logP（脂水分配系数）：反映亲脂性，类药通常不超过 5。
- TPSA（拓扑极性表面积）：影响膜透过性与口服吸收，通常不超过 140 Å²。
- 可旋转键数 Rotatable bonds：反映柔性，通常不超过 10。
- QED（定量类药性评估）：0 到 1 的综合评分，越接近 1 越像药。
- SA score（合成可及性评分）：数值越小越容易合成，通常要求 ≤ 5。
- Lipinski 类药五规则违反数：违反项越少越好，理想为 0。规则包括 MW ≤ 500、logP ≤ 5、氢键供体 ≤ 5、氢键受体 ≤ 10。

### 对接打分
- DiffDock score：基于深度学习的对接置信度分数，数值越负表示结合越可信/越强。
- Vina score：AutoDock Vina 的物理结合自由能估计（kcal/mol），数值越负结合越强，通常 ≤ -8 视为较强结合。

### 分子动力学
- Protein CA RMSD：蛋白质骨架 Cα 原子相对初始结构的均方根偏差，反映蛋白稳定性，一般 < 2.8 Å 视为稳定。
- Ligand RMSD：配体相对初始姿态的均方根偏差，一般 < 4.0 Å 视为结合姿态稳定。
- Stability：综合 RMSD 给出的稳定性判定（如 Good 表示结合稳定）。

## 常见问题

- 为什么要 DiffDock 和 Vina 两种对接？DiffDock 是深度学习方法、速度快，Vina 是物理打分方法，两者交叉验证提高可靠性。
- 为什么要做分子动力学？对接只给静态姿态，MD 在时间尺度上检验结合是否真正稳定。
- Stage 2 之后为什么分子数大幅减少？过滤剔除不符合成药性的分子，Butina 聚类再去除结构相似的冗余，只保留代表分子。
