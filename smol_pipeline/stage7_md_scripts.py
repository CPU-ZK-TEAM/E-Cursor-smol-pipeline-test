"""Stage 7: 为每个 MD 候选生成 GROMACS 输入脚本和 MDP 文件。

输出 em.mdp, nvt.mdp, npt.mdp, md.mdp, run_md.sh。
"""

import os
from pathlib import Path

import pandas as pd

from smol_pipeline.config import resolve_path


MDP_TEMPLATES = {
    "em.mdp": """integrator = steep
emtol = 1000.0
emstep = 0.01
nsteps = 50000
nstlist = 10
cutoff-scheme = Verlet
vdwtype = cutoff
rvdw = 1.2
coulombtype = PME
rcoulomb = 1.2
pbc = xyz
""",
}

_NVT_FMT = """integrator = md
dt = 0.002
nsteps = {nsteps}
nstxout = 500
nstvout = 500
nstenergy = 500
nstlog = 500
tcoupl = V-rescale
tc-grps = System
tau_t = 0.1
ref_t = 300
gen_vel = yes
gen_temp = 300
gen_seed = -1
cutoff-scheme = Verlet
vdwtype = cutoff
rvdw = 1.2
coulombtype = PME
rcoulomb = 1.2
pbc = xyz
"""

_NPT_FMT = """integrator = md
dt = 0.002
nsteps = {nsteps}
nstxout = 1000
nstenergy = 1000
nstlog = 1000
tcoupl = V-rescale
tc-grps = System
tau_t = 0.1
ref_t = 300
pcoupl = Parrinello-Rahman
pcoupltype = isotropic
tau_p = 2.0
ref_p = 1.0
compressibility = 4.5e-5
gen_vel = no
cutoff-scheme = Verlet
vdwtype = cutoff
rvdw = 1.2
coulombtype = PME
rcoulomb = 1.2
pbc = xyz
"""

_MD_FMT = """integrator = md
dt = 0.002
nsteps = {nsteps}
nstxout = 5000
nstvout = 5000
nstenergy = 5000
nstlog = 5000
tcoupl = V-rescale
tc-grps = System
tau_t = 0.1
ref_t = 300
pcoupl = Parrinello-Rahman
pcoupltype = isotropic
tau_p = 2.0
ref_p = 1.0
compressibility = 4.5e-5
cutoff-scheme = Verlet
vdwtype = cutoff
rvdw = 1.2
coulombtype = PME
rcoulomb = 1.2
pbc = xyz
"""


def run(cfg: dict) -> str:
    """运行 Stage 7，为每个候选生成 GROMACS 脚本。"""
    list_csv = resolve_path(cfg, "output_root") / "md_candidates/md_simulation_list.csv"
    ms = cfg["md_scripts"]

    if not list_csv.exists():
        raise FileNotFoundError(f"Stage 6 产物缺失: {list_csv}")

    candidates = pd.read_csv(list_csv)

    for _, row in candidates.iterrows():
        name = row["ligand_name"]
        work_dir = Path(row["dir"]) / "gromacs_simple"

        complex_pdb = work_dir / "complex.pdb"
        if not complex_pdb.exists():
            print(f"  跳过 {name}: complex.pdb 不存在")
            continue

        work_dir.mkdir(parents=True, exist_ok=True)

        # em.mdp
        with open(work_dir / "em.mdp", "w") as f:
            f.write(MDP_TEMPLATES["em.mdp"])

        # nvt.mdp
        with open(work_dir / "nvt.mdp", "w") as f:
            f.write(_NVT_FMT.format(nsteps=ms["nvt_steps"]))

        # npt.mdp
        with open(work_dir / "npt.mdp", "w") as f:
            f.write(_NPT_FMT.format(nsteps=ms["npt_steps"]))

        # md.mdp
        with open(work_dir / "md.mdp", "w") as f:
            f.write(_MD_FMT.format(nsteps=ms["production_steps"]))

        # run_md.sh
        with open(work_dir / "run_md.sh", "w") as f:
            f.write(f"""#!/bin/bash
cd {work_dir.absolute()}

echo "=== {name} MD ==="

gmx grompp -f em.mdp -c complex.pdb -p topol.top -o em.tpr -maxwarn 10
gmx mdrun -deffnm em -v

gmx grompp -f nvt.mdp -c em.gro -p topol.top -o nvt.tpr -maxwarn 10
gmx mdrun -deffnm nvt -v

gmx grompp -f npt.mdp -c nvt.gro -p topol.top -o npt.tpr -maxwarn 10
gmx mdrun -deffnm npt -v

gmx grompp -f md.mdp -c npt.gro -p topol.top -o md.tpr -maxwarn 10
gmx mdrun -deffnm md -v

echo "=== {name} 完成 ==="
""")

        os.chmod(work_dir / "run_md.sh", 0o755)
        print(f"  ✓ {name} 脚本已生成")

    print(f"[Stage 7] 完成，{len(candidates)} 个体系的 GROMACS 脚本生成完毕")
    return str(list_csv.parent)