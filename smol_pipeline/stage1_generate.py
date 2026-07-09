"""Stage 1: MolMIM 变体生成。

读取种子 Excel，调用 MolMIM NIM API 为每个种子生成 target_per_seed 个变体。
支持断点续传——已生成的分子直接跳过。
"""

import pandas as pd

from smol_pipeline.config import resolve_path
from smol_pipeline.utils.molmim import generate_batch


def run(cfg: dict) -> str:
    """运行 Stage 1，返回输出 CSV 路径。"""
    excel_path = resolve_path(cfg, "seed_excel")
    output_csv = resolve_path(cfg, "output_root") / "generated_variants.csv"

    # 断点续传
    if output_csv.exists():
        existing = pd.read_csv(output_csv)
        print(f"[Stage 1] 检测到已有 {len(existing)} 条记录，断点续传")
    else:
        print(f"[Stage 1] 读取种子文件: {excel_path}")

    df = pd.read_excel(excel_path)

    # 自动识别 SMILES 列
    smiles_col = None
    for col in df.columns:
        if str(col).lower().strip() == "smiles":
            smiles_col = col
            break
    if smiles_col is None:
        raise ValueError("Excel 中未找到 'smiles' 列")

    smiles_list = [
        str(v).strip()
        for v in df[smiles_col]
        if (
            str(v).strip()
            and str(v).strip().lower() not in ("nan", "none", "", "smiles", "string")
        )
    ]
    print(f"[Stage 1] 共 {len(smiles_list)} 个有效种子，每种子生成 {cfg['molmim']['target_per_seed']} 个变体")

    generate_batch(
        smiles_list=smiles_list,
        molmim_url=cfg["molmim"]["api_url"],
        target_per_seed=cfg["molmim"]["target_per_seed"],
        batch_size=cfg["molmim"]["batch_size"],
        scaled_radius=cfg["molmim"]["scaled_radius"],
        timeout=cfg["molmim"]["timeout"],
        output_csv=str(output_csv),
    )

    final_df = pd.read_csv(output_csv)
    print(f"[Stage 1] 完成，共生成 {len(final_df)} 个变体 → {output_csv}")
    return str(output_csv)