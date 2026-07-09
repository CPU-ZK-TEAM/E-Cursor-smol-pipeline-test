"""RDKit 分子处理工具函数。"""

from typing import Optional

import numpy as np
from rdkit import Chem, DataStructs
from rdkit.Chem import (
    AllChem,
    Crippen,
    Descriptors,
    Lipinski,
    rdFingerprintGenerator,
    rdMolDescriptors,
)
from rdkit.Chem.QED import qed
from rdkit.ML.Cluster import Butina


def safe_sa_score(mol) -> float:
    """计算 SA Score，fallback 到启发式。"""
    try:
        from rdkit.Contrib.SA_Score import sascorer
        return float(sascorer.calculateScore(mol))
    except Exception:
        return 1.0 + mol.GetNumHeavyAtoms() / 20.0 + Lipinski.RingCount(mol) * 0.25


def filter_molecule(mol, cfg: dict) -> tuple[bool, dict]:
    """对单个分子做多维度过滤。返回 (通过?, 属性字典)。"""
    mw = Descriptors.MolWt(mol)
    logp = Crippen.MolLogP(mol)
    tpsa = rdMolDescriptors.CalcTPSA(mol)
    rotatable = Lipinski.NumRotatableBonds(mol)
    sa = safe_sa_score(mol)
    qed_score = qed(mol)

    lipinski_violations = sum([
        mw > cfg["max_mw"],
        logp > cfg["max_logp"],
        Lipinski.NumHDonors(mol) > 5,
        Lipinski.NumHAcceptors(mol) > 10,
    ])

    passed = (
        lipinski_violations <= cfg["max_lipinski_violations"]
        and tpsa <= cfg["max_tpsa"]
        and rotatable <= cfg["max_rotatable_bonds"]
        and sa <= cfg["max_sa_score"]
        and qed_score >= cfg["min_qed"]
    )

    return passed, {
        "mw": round(mw, 2),
        "logp": round(logp, 3),
        "tpsa": round(tpsa, 2),
        "rotatable": rotatable,
        "sa_score": round(sa, 3),
        "qed": round(qed_score, 3),
        "lipinski_violations": lipinski_violations,
    }


def smiles_to_mol(smiles: str) -> Optional[Chem.rdchem.Mol]:
    """SMILES → RDKit Mol, 含加氢和 Embed。"""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    mol = Chem.AddHs(mol)
    AllChem.EmbedMolecule(mol, randomSeed=42)
    AllChem.MMFFOptimizeMolecule(mol)
    return mol


def butina_cluster(
    molecules: list[tuple[int, Chem.rdchem.Mol]],
    threshold: float = 0.20,
    batch_size: int = 5000,
) -> list[int]:
    """分批 Butina 聚类，返回代表分子的原始索引列表。"""
    if len(molecules) <= 1:
        return [m[0] for m in molecules]

    mfpgen = rdFingerprintGenerator.GetMorganGenerator(
        radius=2, fpSize=2048, includeChirality=True, useBondTypes=True,
    )

    rep_indices = []
    total_batches = (len(molecules) + batch_size - 1) // batch_size

    for batch_idx in range(total_batches):
        start = batch_idx * batch_size
        end = min(start + batch_size, len(molecules))
        batch = molecules[start:end]

        fps = []
        valid_pos = []
        for pos, (_, mol) in enumerate(batch):
            try:
                fp = mfpgen.GetFingerprint(mol)
                fps.append(fp)
                valid_pos.append(pos)
            except Exception:
                continue

        if len(fps) <= 1:
            for p in valid_pos:
                rep_indices.append(batch[p][0])
            continue

        n = len(fps)
        dists = []
        for i in range(1, n):
            sims = DataStructs.BulkTanimotoSimilarity(fps[i], fps[:i])
            dists.extend([1.0 - s for s in sims])

        clusters = Butina.ClusterData(dists, n, threshold, isDistData=True)
        for c in clusters:
            rep_indices.append(batch[valid_pos[c[0]]][0])

    return sorted(set(rep_indices))