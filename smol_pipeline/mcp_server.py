"""AIDD MCP 服务器 —— 把 smol-pipeline 的能力暴露给 WeKnora 的 ReAct Agent。

传输用 SSE（WeKnora 出站 MCP 连接禁用 stdio），默认监听 0.0.0.0:8010，
SSE 端点为 http://<host>:8010/sse。

工具分两类：
  - 真跑：调用 RDKit 实时计算分子性质 / 过滤（Stage 2 核心逻辑）。
  - 演示：读取 examples/output/ 的现成结果（生成 / 对接 / MD 等重计算阶段，
    当前环境未接入 NVIDIA NIM / Vina / GROMACS）。

启动：
    python -m smol_pipeline.mcp_server
可用环境变量覆盖：AIDD_MCP_HOST、AIDD_MCP_PORT。
"""

import os
from pathlib import Path
from typing import Optional

import pandas as pd
from mcp.server.fastmcp import FastMCP
from rdkit import Chem

from smol_pipeline.config import load_config
from smol_pipeline.utils.chem import filter_molecule

PROJECT_ROOT = Path(__file__).parent.parent
EXAMPLES_DIR = PROJECT_ROOT / "examples" / "output"
CONFIG_PATH = PROJECT_ROOT / "config.yaml"

DEMO_NOTE = "演示数据（当前环境未接入 NIM/Vina/GROMACS，返回 examples/output 中的示例结果）"

# 过滤阈值缺省值（config.yaml 缺失时兜底）
_DEFAULT_FILTER = {
    "max_lipinski_violations": 0,
    "max_sa_score": 5.0,
    "max_mw": 500,
    "max_logp": 5.0,
    "max_tpsa": 140,
    "max_rotatable_bonds": 10,
    "min_qed": 0.35,
    "butina_threshold": 0.20,
    "butina_batch_size": 5000,
}

PIPELINE_STAGES = {
    1: "MolMIM 变体生成 —— 为每个种子分子生成大量变体（需 MolMIM NIM）",
    2: "RDKit 多维度过滤 + Butina 聚类去冗余（纯 Python，可真跑）",
    3: "DiffDock 首轮对接打分（需 DiffDock NIM）",
    4: "DiffDock 重跑低分分子（更多姿态 + 保存 JSON）",
    5: "AutoDock Vina 物理对接验证（需 vina）",
    6: "MD 候选筛选（按 Vina 分数挑选进入分子动力学的分子）",
    7: "GROMACS 脚本生成（需 gmx）",
    8: "MD 结果分析（MDAnalysis，RMSD 稳定性判定）",
}

mcp = FastMCP(
    "aidd",
    host=os.environ.get("AIDD_MCP_HOST", "0.0.0.0"),
    port=int(os.environ.get("AIDD_MCP_PORT", "8010")),
)


def _load_filter_cfg() -> dict:
    """加载 config.yaml 的 filter 段，缺失则用兜底默认值。"""
    cfg = dict(_DEFAULT_FILTER)
    try:
        loaded = load_config(str(CONFIG_PATH))
        if isinstance(loaded, dict) and isinstance(loaded.get("filter"), dict):
            cfg.update(loaded["filter"])
    except Exception:
        pass
    return cfg


def _properties(mol, cfg: dict) -> dict:
    """复用 Stage 2 的 filter_molecule 计算属性（忽略是否通过）。"""
    _, props = filter_molecule(mol, cfg)
    return props


def _read_example(filename: str) -> Optional[pd.DataFrame]:
    path = EXAMPLES_DIR / filename
    if not path.exists():
        return None
    return pd.read_csv(path)


@mcp.tool()
def describe_pipeline() -> dict:
    """返回 AIDD 流水线 8 个阶段的说明（用于让用户/Agent 了解整体流程）。"""
    return {
        "name": "smol-pipeline",
        "target": "EGFR 小分子先导化合物优化",
        "stages": {str(k): v for k, v in PIPELINE_STAGES.items()},
    }


@mcp.tool()
def calc_molecule_properties(smiles: str) -> dict:
    """计算单个分子的成药性相关性质（真跑 RDKit）。

    入参 smiles: 分子的 SMILES 字符串。
    返回: mw, logp, tpsa, rotatable, sa_score, qed, lipinski_violations, valid。
    """
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return {"valid": False, "error": f"无法解析 SMILES: {smiles}"}
    props = _properties(mol, _load_filter_cfg())
    props["valid"] = True
    props["smiles"] = smiles
    return props


@mcp.tool()
def filter_single_molecule(smiles: str, thresholds: Optional[dict] = None) -> dict:
    """判断单个分子是否通过 Stage 2 成药性过滤（真跑 RDKit）。

    入参:
      smiles: 分子 SMILES。
      thresholds: 可选，覆盖默认过滤阈值（如 {"max_mw": 450, "min_qed": 0.4}）。
    返回: passed, properties, thresholds_used。
    """
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return {"valid": False, "error": f"无法解析 SMILES: {smiles}"}
    cfg = _load_filter_cfg()
    if thresholds:
        cfg.update(thresholds)
    passed, props = filter_molecule(mol, cfg)
    return {
        "valid": True,
        "smiles": smiles,
        "passed": passed,
        "properties": props,
        "thresholds_used": cfg,
    }


@mcp.tool()
def filter_molecules(smiles_list: list[str], thresholds: Optional[dict] = None) -> dict:
    """批量过滤一组分子（真跑 RDKit；不含 Butina 聚类，避免大批量耗时）。

    入参:
      smiles_list: SMILES 列表。
      thresholds: 可选，覆盖默认过滤阈值。
    返回: results（每个分子的 passed + 属性）与汇总计数。
    """
    cfg = _load_filter_cfg()
    if thresholds:
        cfg.update(thresholds)

    results = []
    passed_count = 0
    for smi in smiles_list:
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            results.append({"smiles": smi, "valid": False, "passed": False})
            continue
        passed, props = filter_molecule(mol, cfg)
        passed_count += int(passed)
        results.append({"smiles": smi, "valid": True, "passed": passed, "properties": props})

    return {
        "total": len(smiles_list),
        "passed_count": passed_count,
        "rejected_count": len(smiles_list) - passed_count,
        "thresholds_used": cfg,
        "results": results,
    }


@mcp.tool()
def get_example_candidates(top_n: int = 10) -> dict:
    """获取 Stage 2 过滤后的候选分子（演示数据，按 qed 降序取前 top_n）。"""
    df = _read_example("stage2_final_candidates.csv")
    if df is None:
        return {"error": "示例数据缺失: stage2_final_candidates.csv"}
    if "qed" in df.columns:
        df = df.sort_values("qed", ascending=False)
    rows = df.head(top_n).to_dict(orient="records")
    return {"note": DEMO_NOTE, "count": len(rows), "candidates": rows}


@mcp.tool()
def get_docking_results(top_n: int = 10) -> dict:
    """获取对接打分结果（演示数据）。DiffDock 与 Vina 分数越负越好。"""
    diff = _read_example("stage4_diffdock_rescored.csv")
    vina = _read_example("stage5_vina_summary.csv")
    out: dict = {"note": DEMO_NOTE}

    if vina is not None:
        v = vina.sort_values("vina_score").head(top_n)
        out["vina_top"] = v.to_dict(orient="records")
    if diff is not None:
        cols = [c for c in ["parent_id", "generated_smiles", "diffdock_score"] if c in diff.columns]
        d = diff[cols].sort_values("diffdock_score").head(top_n) if "diffdock_score" in diff.columns else diff[cols].head(top_n)
        out["diffdock_top"] = d.to_dict(orient="records")
    if vina is None and diff is None:
        return {"error": "示例数据缺失: stage4/stage5 CSV"}
    return out


@mcp.tool()
def get_md_summary() -> dict:
    """获取分子动力学（MD）稳定性汇总（演示数据）。"""
    df = _read_example("stage8_md_analysis.csv")
    if df is None:
        return {"error": "示例数据缺失: stage8_md_analysis.csv"}
    return {
        "note": DEMO_NOTE,
        "count": len(df),
        "summary": df.to_dict(orient="records"),
    }


@mcp.tool()
def run_pipeline_stage(stage: int, smiles: Optional[str] = None) -> dict:
    """触发某一阶段。Stage 2 真跑 RDKit 过滤；其余阶段返回演示数据。

    入参:
      stage: 1-8。
      smiles: Stage 2 需要，传单个分子 SMILES。
    """
    if stage not in PIPELINE_STAGES:
        return {"error": "stage 必须为 1-8"}

    desc = PIPELINE_STAGES[stage]

    if stage == 2:
        if not smiles:
            return {"stage": 2, "description": desc, "error": "Stage 2 需要提供 smiles 参数"}
        return {"stage": 2, "description": desc, "real": True, "result": filter_single_molecule(smiles)}

    example_map = {
        3: "stage4_diffdock_rescored.csv",
        4: "stage4_diffdock_rescored.csv",
        5: "stage5_vina_summary.csv",
        8: "stage8_md_analysis.csv",
    }
    if stage in example_map:
        df = _read_example(example_map[stage])
        preview = df.head(10).to_dict(orient="records") if df is not None else None
        return {"stage": stage, "description": desc, "real": False, "note": DEMO_NOTE, "preview": preview}

    return {"stage": stage, "description": desc, "real": False, "note": DEMO_NOTE}


def main():
    mcp.run(transport="sse")


if __name__ == "__main__":
    main()
