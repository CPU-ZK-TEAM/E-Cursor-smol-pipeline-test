"""Stage 5: AutoDock Vina 传统对接验证。

从 Stage 4 的 DiffDock JSON 中提取最佳构象，转为 SDF/PDBQT，
调用 Vina 进行物理对接打分。
"""

import json
import os
import re
import subprocess
from pathlib import Path

import pandas as pd

from smol_pipeline.config import resolve_path
from smol_pipeline.utils.chem import smiles_to_mol


def run(cfg: dict) -> str:
    """运行 Stage 5，返回 Vina 结果汇总 CSV 路径。"""
    input_csv = resolve_path(cfg, "output_root") / "diffdock_rescored.csv"
    json_dir = resolve_path(cfg, "output_root") / "diffdock_json"
    receptor_pdbqt = resolve_path(cfg, "receptor_pdbqt")
    output_dir = resolve_path(cfg, "output_root") / "vina_results"
    vc = cfg["vina"]

    if not input_csv.exists():
        raise FileNotFoundError(f"Stage 4 产物缺失: {input_csv}")

    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(input_csv)

    results = []
    processed = 0

    for idx, row in df.iterrows():
        score = row.get("diffdock_score", -999)
        if score is not None and score <= -1.0:
            continue

        pid = int(row["parent_id"])
        smiles = row.get("generated_smiles")

        # 查找 JSON 文件
        json_path = None
        for name in [f"{pid}.json", f"{pid}_{idx}.json", f"{idx}_{pid}.json"]:
            p = json_dir / name
            if p.exists():
                json_path = p
                break
        if not json_path:
            continue

        try:
            mol = smiles_to_mol(smiles)
            if mol is None:
                continue

            sdf_file = output_dir / f"lig_{idx}_{pid}.sdf"
        except Exception:
            continue

        if (Chem < missing -- nope we need to import Chem) --
        
        Actually wait, I already have smiles_to_mol which handles Chem. But I also need `Chem.MolToMolFile` here. Let me just use the RDKit import directly.

Let me rewrite stage5_vina properly.<｜end▁of▁thinking｜>

<｜｜DSML｜｜tool_calls>
<｜｜DSML｜｜invoke name="Write">
<｜｜DSML｜｜parameter name="contents" string="true">"""Stage 5: AutoDock Vina 传统对接验证。

从 Stage 4 的 DiffDock JSON 中提取最佳构象，转为 SDF/PDBQT，
调用 Vina 进行物理对接打分。
"""

import json
import os
import re
import subprocess
from pathlib import Path

import pandas as pd
from rdkit import Chem
from rdkit.Chem import AllChem

from smol_pipeline.config import resolve_path


def run(cfg: dict) -> str:
    """运行 Stage 5，返回 Vina 结果汇总 CSV 路径。"""
    input_csv = resolve_path(cfg, "output_root") / "diffdock_rescored.csv"
    json_dir = resolve_path(cfg, "output_root") / "diffdock_json"
    receptor_pdbqt = resolve_path(cfg, "receptor_pdbqt")
    output_dir = resolve_path(cfg, "output_root") / "vina_results"
    vc = cfg["vina"]

    if not input_csv.exists():
        raise FileNotFoundError(f"Stage 4 产物缺失: {input_csv}")

    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(input_csv)

    results = []
    for idx, row in df.iterrows():
        score = row.get("diffdock_score", -999)
        if score is not None and score <= -1.0:
            continue

        pid = int(row["parent_id"])
        smiles = row.get("generated_smiles")
        if not smiles:
            continue

        # 查找 JSON
        json_path = None
        for name in [f"{pid}.json", f"{pid}_{idx}.json", f"{idx}_{pid}.json"]:
            p = json_dir / name
            if p.exists():
                json_path = p
                break
        if not json_path:
            continue

        try:
            mol = Chem.MolFromSmiles(smiles)
            if mol is None:
                continue
            mol = Chem.AddHs(mol)
            AllChem.EmbedMolecule(mol, randomSeed=42)
            AllChem.MMFFOptimizeMolecule(mol)

            sdf_file = str(output_dir / f"lig_{idx}_{pid}.sdf")
            pdbqt_file = str(output_dir / f"lig_{idx}_{pid}.pdbqt")
            Chem.MolToMolFile(mol, sdf_file)

            subprocess.run(
                ["mk_prepare_ligand.py", "-i", sdf_file, "-o", pdbqt_file],
                check=True, capture_output=True,
            )

            vina_out = str(output_dir / f"lig_{idx}_{pid}_vina.pdbqt")
            cmd = [
                "vina", "--receptor", str(receptor_pdbqt),
                "--ligand", pdbqt_file,
                "--center_x", str(vc["box_center"][0]),
                "--center_y", str(vc["box_center"][1]),
                "--center_z", str(vc["box_center"][2]),
                "--size_x", str(vc["box_size"][0]),
                "--size_y", str(vc["box_size"][1]),
                "--size_z", str(vc["box_size"][2]),
                "--exhaustiveness", str(vc["exhaustiveness"]),
                "--num_modes", str(vc["num_modes"]),
                "--out", vina_out,
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)

            vina_score = None
            match = re.search(r"VINA RESULT:\s+(-?\d+\.\d+)", result.stdout)
            if match:
                vina_score = float(match.group(1))

            tag = f"{vina_score:.3f}" if vina_score is not None else "N/A"
            print(f"[{idx:4d}] DiffDock={score:6.3f} Vina={tag}")

            results.append({
                "index": idx, "parent_id": pid,
                "diffdock_score": score, "vina_score": vina_score,
            })
        except Exception as e:
            print(f"[{idx}] 错误: {str(e)[:120]}")

    result_df = pd.DataFrame(results)
    summary_path = output_dir / "vina_results_summary.csv"
    result_df.to_csv(summary_path, index=False)

    good = result_df[result_df["vina_score"] <= -7.5] if "vina_score" in result_df.columns else result_df
    print(f"[Stage 5] 完成，共 {len(results)} 个对接，Vina ≤ -7.5 的有 {len(good)} 个")
    return str(summary_path)