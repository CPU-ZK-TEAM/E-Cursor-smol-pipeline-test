"""Stage 3: DiffDock 首轮对接（5 姿态快速粗筛）。

对 Stage 2 产出的每个候选分子调用 DiffDock NIM API 进行 AI 对接打分。
"""

import time
from pathlib import Path

import pandas as pd
from tqdm import tqdm

from smol_pipeline.config import resolve_path
from smol_pipeline.utils.diffdock import docking_generate


def run(cfg: dict) -> str:
    """运行 Stage 3，返回输出 CSV 路径。"""
    input_csv = resolve_path(cfg, "output_root") / "filtered_candidates.csv"
    output_csv = resolve_path(cfg, "output_root") / "diffdock_scored.csv"
    protein_pdb_path = resolve_path(cfg, "protein_pdb")
    dc = cfg["diffdock"]

    if not input_csv.exists():
        raise FileNotFoundError(f"Stage 2 产物缺失: {input_csv}")

    df = pd.read_csv(input_csv)
    protein_pdb = Path(protein_pdb_path).read_text(encoding="utf-8")
    print(f"[Stage 3] 共 {len(df)} 个分子待对接")

    results = []
    for row in tqdm(df.itertuples(index=False), total=len(df), desc="DiffDock 对接"):
        try:
            score, data, status = docking_generate(
                protein_pdb=protein_pdb,
                ligand_smiles=row.generated_smiles,
                diffdock_url=dc["api_url"],
                num_poses=dc["num_poses"],
                time_divisions=dc["time_divisions"],
                steps=dc["steps"],
                timeout=dc["timeout"],
            )
        except Exception as e:
            score, status = None, "exception"

        result = row._asdict()
        result["diffdock_score"] = score
        result["status"] = status
        results.append(result)
        time.sleep(1.5)

    result_df = pd.DataFrame(results)
    # 新列放在末尾
    for col in ["diffdock_score", "status"]:
        if col in result_df.columns:
            result_df[col] = result_df.pop(col)
    result_df.to_csv(output_csv, index=False)

    scored = result_df["diffdock_score"].notna().sum()
    print(f"[Stage 3] 完成，{len(results)} 个对接，{scored} 个有分数 → {output_csv}")
    return str(output_csv)