"""DiffDock NIM API 客户端。"""

import re
import time
import json
from pathlib import Path
from typing import Optional

import requests


def docking_generate(
    protein_pdb: str,
    ligand_smiles: str,
    diffdock_url: str,
    num_poses: int = 5,
    time_divisions: int = 20,
    steps: int = 18,
    timeout: int = 300,
) -> tuple[Optional[float], dict, str]:
    """调用 DiffDock /molecular-docking/diffdock/generate。
    
    返回: (score, raw_data, status)
    """
    payload = {
        "protein": protein_pdb,
        "ligand": ligand_smiles,
        "ligand_file_type": "txt",
        "num_poses": num_poses,
        "time_divisions": time_divisions,
        "steps": steps,
        "save_trajectory": False,
        "skip_gen_conformer": False,
        "is_staged": False,
    }

    response = requests.post(
        f"{diffdock_url}/molecular-docking/diffdock/generate",
        json=payload,
        timeout=timeout,
    )

    if response.status_code != 200:
        return None, {}, f"http_{response.status_code}"

    try:
        data = response.json()
    except Exception:
        return None, {}, "json_parse_error"

    score = _extract_score(data)
    status = "success" if score is not None else "success_no_score"
    return score, data, status


def _extract_score(data) -> Optional[float]:
    """从 DiffDock 返回中提取对接分数。"""
    if not isinstance(data, dict):
        return None

    # 优先 position_confidence
    if "position_confidence" in data:
        conf_list = data["position_confidence"]
        if isinstance(conf_list, list) and conf_list:
            return float(min(conf_list))

    # 备选: ligand_positions 中的字段
    for pose in (data.get("ligand_positions") or []):
        if isinstance(pose, dict):
            for key in ["confidence", "score", "diffdock_score", "pose_score"]:
                if key in pose:
                    try:
                        return float(pose[key])
                    except (ValueError, TypeError):
                        continue

    # 最后手段: 正则找浮点数
    raw = str(data)[:2000]
    numbers = re.findall(r"-?\d+\.\d+", raw)
    return float(numbers[0]) if numbers else None


def save_json(data, path: str):
    """保存原始 JSON 响应。"""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if isinstance(data, (dict, list)):
            json.dump(data, f, ensure_ascii=False, indent=2)
        else:
            f.write(str(data))