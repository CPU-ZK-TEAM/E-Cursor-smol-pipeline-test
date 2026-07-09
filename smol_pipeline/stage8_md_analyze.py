"""Stage 8: MD 结果批量分析。

使用 MDAnalysis 读取 equil.pdb + trajectory，计算蛋白质 CA RMSD 和配体 RMSD。
"""

import numpy as np
import pandas as pd
from pathlib import Path

import MDAnalysis as mda
from MDAnalysis.analysis import rms

from smol_pipeline.config import resolve_path


def run(cfg: dict) -> str:
    """运行 Stage 8，返回分析汇总 CSV 路径。"""
    md_results_dir = resolve_path(cfg, "output_root") / "md_results"
    output_csv = resolve_path(cfg, "output_root") / "md_analysis_summary.csv"
    ac = cfg["md_analyze"]

    if not md_results_dir.exists():
        raise FileNotFoundError(f"MD 结果目录不存在: {md_results_dir}")

    results = []
    print("[Stage 8] 开始批量 MD 分析")

    for lig_dir in sorted(md_results_dir.glob("lig_*")):
        if not lig_dir.is_dir():
            continue

        name = lig_dir.name
        pdb_files = list(lig_dir.glob("*equil.pdb"))
        dcd_files = list(lig_dir.glob("*.dcd"))

        if not pdb_files or not dcd_files:
            print(f"  ⚠ {name} 缺少文件，跳过")
            continue

        try:
            u = mda.Universe(str(pdb_files[0]), str(dcd_files[0]))
            protein = u.select_atoms("protein")
            ca = protein.select_atoms("name CA")

            if len(ca) == 0:
                raise ValueError("未找到 CA 原子")

            print(f"  处理 {name} | 帧: {len(u.trajectory)} | CA: {len(ca)}")

            R = rms.RMSD(ca, reference=u, select="name CA",
                         groupselections=["protein", "not protein"])
            R.run()

            n_frames = len(R.rmsd)
            last_half = max(1, int(n_frames * 0.5))

            prot_rmsd = float(R.rmsd[last_half:, 2].mean())
            lig_rmsd = float(R.rmsd[last_half:, 3].mean())

            stable = (
                "Good"
                if prot_rmsd < ac["protein_rmsd_threshold"]
                and lig_rmsd < ac["ligand_rmsd_threshold"]
                else "Warning"
            )

            results.append({
                "Ligand": name,
                "Protein_CA_RMSD_Avg": round(prot_rmsd, 3),
                "Ligand_RMSD_Avg": round(lig_rmsd, 3),
                "Frames": n_frames,
                "Stability": stable,
            })
            print(f"    Prot {prot_rmsd:.2f}Å | Lig {lig_rmsd:.2f}Å | {stable}")

        except Exception as e:
            print(f"  ❌ {name} 失败: {e}")
            results.append({
                "Ligand": name,
                "Protein_CA_RMSD_Avg": np.nan,
                "Ligand_RMSD_Avg": np.nan,
                "Frames": 0,
                "Stability": "Error",
            })

    df = pd.DataFrame(results).sort_values("Protein_CA_RMSD_Avg")
    df.to_csv(output_csv, index=False)
    print(f"[Stage 8] 完成，{len(results)} 个配体分析 → {output_csv}")
    print(df[["Ligand", "Protein_CA_RMSD_Avg", "Ligand_RMSD_Avg", "Stability"]])
    return str(output_csv)