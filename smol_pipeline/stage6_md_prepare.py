"""Stage 6: MD 候选分子筛选与准备。

从 Vina 结果中选出 top_n 个最优分子，复制 PDBQT 文件到 MD 工作目录。
"""

import os
import subprocess

import pandas as pd

from smol_pipeline.config import resolve_path


def run(cfg: dict) -> str:
    """运行 Stage 6，返回 MD 候选列表 CSV 路径。"""
    vina_summary = resolve_path(cfg, "output_root") / "vina_results/vina_results_summary.csv"
    vina_dir = resolve_path(cfg, "output_root") / "vina_results"
    output_dir = resolve_path(cfg, "output_root") / "md_candidates"
    mc = cfg["md_prepare"]

    if not vina_summary.exists():
        raise FileNotFoundError(f"Stage 5 产物缺失: {vina_summary}")

    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(vina_summary)

    # 筛选 Vina score ≤ threshold
    good = df[df["vina_score"] <= mc["vina_threshold"]].sort_values("vina_score")
    selected = good.head(mc["top_n"]).copy()
    print(f"[Stage 6] Vina ≤ {mc['vina_threshold']}: {len(good)} 个，选取 Top {len(selected)} 个")

    md_list = []
    for _, row in selected.iterrows():
        idx = int(row["index"])
        pid = int(row["parent_id"])
        name = f"lig_{idx}_{pid}"
        ligand_pdbqt = vina_dir / f"{name}_vina.pdbqt"

        target = output_dir / name
        target.mkdir(parents=True, exist_ok=True)

        if ligand_pdbqt.exists():
            subprocess.run(
                f"cp {ligand_pdbqt} {target}/{name}.pdbqt", shell=True,
            )
            md_list.append({
                "rank": len(md_list) + 1,
                "index": idx,
                "parent_id": pid,
                "vina_score": row["vina_score"],
                "ligand_name": name,
                "dir": str(target),
            })
            print(f"  ✓ {name} (Vina={row['vina_score']:.3f})")

    list_csv = output_dir / "md_simulation_list.csv"
    pd.DataFrame(md_list).to_csv(list_csv, index=False)
    print(f"[Stage 6] 完成，{len(md_list)} 个候选准备就绪 → {list_csv}")
    return str(list_csv)