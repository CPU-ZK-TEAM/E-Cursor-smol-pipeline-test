"""MolMIM NIM API 客户端。"""

import time
import requests
from tqdm import tqdm


def generate_variants(
    smiles: str,
    molmim_url: str,
    num_molecules: int,
    scaled_radius: float = 0.75,
    timeout: int = 90,
) -> list[str]:
    """调用 MolMIM /sampling 生成变体 SMILES 列表。"""
    payload = {
        "sequences": [smiles],
        "num_molecules": num_molecules,
        "scaled_radius": scaled_radius,
        "beam_size": 1,
    }

    response = requests.post(
        f"{molmim_url}/sampling", json=payload, timeout=timeout
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"MolMIM 请求失败 (HTTP {response.status_code}): {response.text[:300]}"
        )

    data = response.json()
    results = []
    for item in data.get("generated", []):
        if isinstance(item, list):
            for sub in item:
                if isinstance(sub, str) and sub.strip():
                    results.append(sub.strip())
        elif isinstance(item, str) and item.strip():
            results.append(item.strip())
    return results


def generate_batch(
    smiles_list: list[str],
    molmim_url: str,
    target_per_seed: int,
    batch_size: int = 8,
    scaled_radius: float = 0.75,
    timeout: int = 90,
    output_csv: str = None,
):
    """批量生成：每个种子分子 target_per_seed 个变体，实时写入 CSV。"""
    import pandas as pd
    from pathlib import Path

    if output_csv:
        Path(output_csv).parent.mkdir(parents=True, exist_ok=True)

    all_rows = []

    for idx, smiles in enumerate(tqdm(smiles_list, desc="MolMIM 生成")):
        generated = 0
        retries = 0

        while generated < target_per_seed and retries < 10:
            cur_batch = min(batch_size, target_per_seed - generated)
            try:
                variants = generate_variants(
                    smiles, molmim_url, cur_batch, scaled_radius, timeout
                )
                for v in variants:
                    all_rows.append({
                        "parent_id": idx,
                        "original_smiles": smiles,
                        "generated_smiles": v,
                    })
                generated += len(variants)
                retries = 0
            except Exception as e:
                retries += 1
                time.sleep(2 ** retries)
                if retries >= 10:
                    raise RuntimeError(f"种子 {idx} 连续失败 10 次") from e

            # 实时保存防崩溃
            if output_csv and all_rows:
                pd.DataFrame(all_rows).to_csv(output_csv, index=False)
            time.sleep(1.2)

    return all_rows