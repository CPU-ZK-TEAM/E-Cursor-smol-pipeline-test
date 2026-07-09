"""YAML 配置加载器。"""

from pathlib import Path
import yaml


def load_config(config_path: str = "config.yaml") -> dict:
    """加载 YAML 配置文件并返回字典。"""
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_path(cfg: dict, key: str) -> Path:
    """将配置中的相对路径解析为项目根目录下的绝对路径。"""
    project_root = Path(__file__).parent.parent
    p = Path(cfg["paths"].get(key, key))
    if not p.is_absolute():
        p = project_root / p
    return p