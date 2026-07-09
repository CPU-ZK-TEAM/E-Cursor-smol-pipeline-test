"""Stage 2: RDKit 多维度过滤 + Butina 聚类去重。

读取 Stage 1 产物，按 Lipinski/SA/MW/LogP/TPSA/RotBonds/QED 过滤，
再用 Butina 聚类去除结构冗余。
"""

import pandas as pd
from rdkit import Chem
from tqdm import tqdm

from smol_pipeline.config import resolve_path
from smol_pipeline.utils.chem import filter_molecule, butina_cluster


def run(cfg: dict) -> str:
    """运行 Stage 2，返回输出 CSV 路径。"""
    input_csv = resolve_path(cfg, "output_root") / "generated_variants.csv"
    output_csv = resolve_path(cfg, "output_root") / "filtered_candidates.csv"
    filter_cfg = cfg["filter"]

    if not input_csv.exists():
        raise FileNotFoundError(f"Stage 1 产物缺失: {input_csv}")

    df = pd.read_csv(input_csv)
    smiles_list = df["generated_smiles"].astype(str).tolist()
    print(f"[Stage 2] 读取 {len(smiles_list)} 个分子，开始多维度过滤")

    # RDKit 过滤
    accepted = []
    rejected = 0
    for i, smi in enumerate(tqdm(smiles_list, desc="RDKit 过滤")):
        try:
            mol = Chem.MolFromSmiles(smi)
            if mol is None:
                rejected += 1
                continue

            passed, props = filter_molecule(mol, filter_cfg)
            if passed:
                accepted.append((i, smi, mol, props))
            else:
                rejected += 1
        except Exception:
            rejected += 1

    print(f"[Stage 2] 过滤完成: 通过 {len(accepted)}, 拒绝 {rejected}")

    # Butina 聚类
    mols_for_cluster = [(a[0], a[2]) for a in accepted]
    rep_indices = butina_cluster(
        mols_for_cluster,
        threshold=filter_cfg["butina_threshold"],
        batch_size=filter_cfg["butina_batch_size"],
    )
    print(f"[Stage 2] Butina 聚类: 保留 {len(rep_indices)} 个代表分子")

    # 输出: 保留原始列 + 附加属性
    result_rows = []
    for idx, smi, mol, props in accepted:
        if idx in rep_indices:
            row = df.iloc[idx].to_dict()
            row.update(props)
            result_rows.append(row)

    result_df = pd.DataFrame(result_rows)
    result_df.to_csv(output_csv, index=False)
    print(f"[Stage 2] 完成，{len(result_df)} 个候选 → {output_csv}")
    return str(output_csv)