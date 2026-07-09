#!/usr/bin/env python3
"""smol-pipeline 主入口 —— 端到端 EGFR 小分子先导化合物优化流水线。

用法:
    python run_pipeline.py --all              # 全流程
    python run_pipeline.py --stage 1          # 只跑 Stage 1
    python run_pipeline.py --from 3           # 从 Stage 3 开始
    python run_pipeline.py --stage 5 --only   # 仅跑 Stage 5，跳过上下游
"""

import argparse
import sys
from pathlib import Path

# 确保项目根在 sys.path 中
sys.path.insert(0, str(Path(__file__).parent))

from smol_pipeline.config import load_config

STAGES = {
    1: ("smol_pipeline.stage1_generate", "MolMIM 变体生成"),
    2: ("smol_pipeline.stage2_filter", "RDKit 过滤 + Butina 聚类"),
    3: ("smol_pipeline.stage3_diffdock", "DiffDock 首轮对接"),
    4: ("smol_pipeline.stage4_diffdock_rescore", "DiffDock 重跑低分分子"),
    5: ("smol_pipeline.stage5_vina", "Vina 物理对接"),
    6: ("smol_pipeline.stage6_md_prepare", "MD 候选筛选"),
    7: ("smol_pipeline.stage7_md_scripts", "GROMACS 脚本生成"),
    8: ("smol_pipeline.stage8_md_analyze", "MD 结果分析（需手动跑完 GROMACS）"),
}


def run_stage(num: int, cfg: dict):
    module_name, description = STAGES[num]
    print(f"\n{'=' * 60}")
    print(f"  Stage {num}: {description}")
    print(f"{'=' * 60}")

    import importlib
    mod = importlib.import_module(module_name)
    result = mod.run(cfg)
    print(f"  → 输出: {result}")
    return result


def main():
    parser = argparse.ArgumentParser(
        description="EGFR 小分子 AIDD 流水线",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run_pipeline.py --all              # 跑全流程
  python run_pipeline.py --stage 2          # 只跑 RDKit 过滤
  python run_pipeline.py --from 4           # 从 DiffDock 重跑开始
  python run_pipeline.py --stage 5 --only   # 仅 Vina，不检查上游
  python run_pipeline.py --config my.yaml   # 使用自定义配置
""",
    )
    parser.add_argument("--config", default="config.yaml", help="YAML 配置文件路径")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="从头到尾跑全流程")
    group.add_argument("--stage", type=int, choices=range(1, 9), help="指定单个阶段")
    group.add_argument("--from", type=int, choices=range(1, 9), dest="from_stage", help="从指定阶段开始跑到底")
    parser.add_argument("--only", action="store_true", help="配合 --stage: 跳上下游检查，仅跑此阶段")
    parser.add_argument("--skip-errors", action="store_true", help="某阶段失败时继续下一阶段")

    args = parser.parse_args()
    cfg = load_config(args.config)

    # 创建输出目录
    output_root = Path(__file__).parent / cfg["paths"]["output_root"]
    output_root.mkdir(parents=True, exist_ok=True)

    if args.all:
        stages = list(range(1, 9))
    elif args.from_stage is not None:
        stages = list(range(args.from_stage, 9))
    else:
        stages = [args.stage]

    for num in stages:
        if args.only and num != args.stage:
            continue

        # 上游检查（--only 跳过）
        if not args.only and num > 1:
            _check_upstream(num, output_root)

        try:
            run_stage(num, cfg)
        except Exception as e:
            print(f"\n[ERROR] Stage {num} 失败: {e}")
            if not args.skip_errors:
                sys.exit(1)

    print(f"\n{'=' * 60}")
    print("  流水线完成")
    print(f"{'=' * 60}")


def _check_upstream(num: int, output_root: Path):
    """检查上游阶段产物是否存在。"""
    upstream = {
        2: "generated_variants.csv",
        3: "filtered_candidates.csv",
        4: "diffdock_scored.csv",
        5: "diffdock_rescored.csv",
        6: "vina_results/vina_results_summary.csv",
        7: "md_candidates/md_simulation_list.csv",
        8: "md_candidates",
    }
    required = upstream.get(num)
    if required:
        p = output_root / required
        if not p.exists():
            print(f"[WARN] 上游产物缺失: {p}")
            print(f"       请先运行 Stage {num - 1}")
            if input("       继续? (y/N): ").strip().lower() != "y":
                sys.exit(0)


if __name__ == "__main__":
    main()