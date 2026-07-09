# smol-pipeline

EGFR 小分子先导化合物优化的端到端 AIDD 流水线。

## 流水线概览

```
test_dataset.xlsx  (种子 SMILES)
      │
Stage 1: MolMIM 变体生成    ← NVIDIA NIM API (localhost:8002)
      │  generated_variants.csv
Stage 2: RDKit 过滤 + Butina 聚类
      │  filtered_candidates.csv
Stage 3: DiffDock 首轮对接   ← NVIDIA NIM API (localhost:8001)
      │  diffdock_scored.csv
Stage 4: DiffDock 重跑低分   ← 10 姿态 + 保存 JSON
      │  diffdock_rescored.csv + diffdock_json/
Stage 5: AutoDock Vina 对接
      │  vina_results/vina_results_summary.csv
Stage 6: MD 候选筛选
      │  md_candidates/md_simulation_list.csv
Stage 7: GROMACS 脚本生成
      │  *.mdp + run_md.sh
Stage 8: MD 结果分析         ← MDAnalysis
      │  md_analysis_summary.csv
```

## 环境要求

- Python 3.10+
- NVIDIA NIM 服务：MolMIM (端口 8002)、DiffDock (端口 8001)
- AutoDock Vina (`vina` 命令可用)
- GROMACS (`gmx` 命令可用，Stage 7-8)
- ACPYPE / mk_prepare_ligand.py (Stage 5)

```bash
pip install -r requirements.txt
```

## 快速开始

### 1. 准备输入

```bash
mkdir -p data
cp /path/to/seed_molecules.xlsx data/
cp /path/to/receptor.pdb data/
cp /path/to/receptor.pdbqt data/
```

### 2. 修改配置

编辑 `config.yaml`：调整 MolMIM / DiffDock API 地址、过滤阈值、Vina box 参数等。

### 3. 运行

```bash
# 全流程
python run_pipeline.py --all

# 单阶段
python run_pipeline.py --stage 2

# 从中间续跑
python run_pipeline.py --from 4

# 跳过上下游检查
python run_pipeline.py --stage 5 --only

# 自定义配置
python run_pipeline.py --all --config my_config.yaml
```

## 目录结构

```
smol-pipeline/
├── config.yaml               # 全局配置（阈值、路径、API地址）
├── run_pipeline.py           # 主入口
├── requirements.txt
├── smol_pipeline/
│   ├── stage1_generate.py    # MolMIM 变体生成
│   ├── stage2_filter.py      # RDKit 多维度过滤 + Butina 聚类
│   ├── stage3_diffdock.py    # DiffDock 首轮对接
│   ├── stage4_diffdock_rescore.py  # DiffDock 重跑
│   ├── stage5_vina.py        # Vina 对接验证
│   ├── stage6_md_prepare.py  # MD 候选筛选
│   ├── stage7_md_scripts.py  # GROMACS 脚本生成
│   ├── stage8_md_analyze.py  # MD 结果分析
│   └── utils/
│       ├── molmim.py         # MolMIM API 客户端
│       ├── diffdock.py       # DiffDock API 客户端
│       └── chem.py           # RDKit 工具函数
├── data/                     # 输入文件（gitignored）
└── output/                   # 所有产物（gitignored）
```

## Stage 说明

| Stage | 必需前提 | 产出 |
|-------|---------|------|
| 1 | MolMIM NIM 运行中 | generated_variants.csv |
| 2 | Stage 1 | filtered_candidates.csv |
| 3 | Stage 2, DiffDock NIM 运行中 | diffdock_scored.csv |
| 4 | Stage 3, DiffDock NIM 运行中 | diffdock_rescored.csv + JSON |
| 5 | Stage 4, Vina 安装 | vina_results_summary.csv |
| 6 | Stage 5 | md_simulation_list.csv |
| 7 | Stage 6, GROMACS 安装 | *.mdp, run_md.sh |
| 8 | GROMACS MD 已完成 | md_analysis_summary.csv |

## 许可

Internal use.