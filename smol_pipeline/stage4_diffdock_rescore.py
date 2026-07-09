"""Stage 4: DiffDock 重跑低分/无分分子（10 姿态 + 保存 JSON）。

筛选 Stage 3 中 score > -1 或为空的分子，以更高精度重跑。
输出完整 JSON 供 Stage 5 提取 3D 构象。
"""

import time
from pathlib import Path

import pandas as pd
from tqdm import tqdm

from smol_pipeline.config import resolve_path
from smol_pipeline.utils.diffdock import docking_generate, save_json


def run(cfg: dict) -> str:
    """运行 Stage 4，返回输出 CSV 路径。"""
    input_csv = resolve_path(cfg, "output_root") / "diffdock_scored.csv"
    output_csv = resolve_path(cfg, "output_root") / "diffdock_rescored.csv"
    json_dir = resolve_path(cfg, "output_root") / "diffdock_json"
    protein_pdb_path = resolve_path(cfg, "protein_pdb")
    dc = cfg["diffdock_rescore"]

    if not input_csv.exists():
        raise FileNotFoundError(f"Stage 3 产物缺失: {input_csv}")

    json_dir.mkdir(parents=True, exist_ok=True)
    protein_pdb = Path(protein_pdb_path).read_text(encoding="utf-8")

    df = pd.read_csv(input_csv)
    threshold = dc["score_threshold"]
    mask = df["diffdock_score"].isna() | (df["diffdock_score"] > threshold)
    to_rescore = df[mask].copy()
    print(f"[Stage 4] 筛选出 {len(to_rescore)} 个需要重跑的分子 (score > {threshold} 或 NaN)")

    # 断点续传
    existing_ids = set()
    if output_csv.exists():
        existing_ids = set(pd.read_csv(output_csv)["parent_id"].astype(str))

    for row in tqdm(to_rescore.itertuples(), total=len(to_rescore), desc="DiffDock 重跑"):
        pid = str(row.parent_id)
        if pid in existing_ids:
            continue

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
            score, data, status = None, {}, "exception"

        # 保存完整 JSON
        save_json(data, str(json_dir / f"{pid}.json"))

        result = row._asdict()
        result["diffdock_score"] = score
        result["status"] = status
        result["rescored"] = True

        # 实时追加写入
        pd.DataFrame([result]).to_csv(
            output_csv, mode="a", header=not output_csv.exists(), index=False,
        )
        existing_ids.add(pid)
        time.sleep(2.0)

    final = pd.read_csv(output_csv)
    print(f"[Stage 4] 完成，共 {len(final)} 条重跑记录 → {output_csv}")
    return str(output_csv)