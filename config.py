"""
Configuration loader — reads config.yaml and provides typed access.
"""

import os
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).parent / "config.yaml"


def load_config() -> dict:
    with open(CONFIG_PATH, "r") as f:
        config = yaml.safe_load(f)

    if os.environ.get("BEDROCK_MODEL_ID"):
        config["llm"]["model_id"] = os.environ["BEDROCK_MODEL_ID"]
    if os.environ.get("AWS_REGION"):
        config["aws"]["region"] = os.environ["AWS_REGION"]
    if os.environ.get("AWS_PROFILE"):
        config["aws"]["profile"] = os.environ["AWS_PROFILE"]

    return config


CONFIG = load_config()
