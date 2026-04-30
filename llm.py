"""
LLM Configuration — Claude via AWS Bedrock.

Reuses the same Bedrock Converse API pattern from the DSP optimizer.
Default model is Sonnet for faster code review (Opus is overkill for most reviews).
"""

import os
import warnings

import boto3
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore", message="Unverified HTTPS request")
from botocore.config import Config as BotoConfig
from langchain_aws import ChatBedrockConverse

from config import CONFIG

MODEL_ID = CONFIG["llm"]["model_id"]
AWS_REGION = CONFIG["aws"]["region"]
AWS_PROFILE = CONFIG["aws"]["profile"]

CA_BUNDLE = "/Library/Application Support/Netskope/STAgent/data/cacertbundle.pem"


def _create_boto3_session() -> boto3.Session:
    os.environ.pop("AWS_BEARER_TOKEN_BEDROCK", None)
    os.environ["AWS_CA_BUNDLE"] = CA_BUNDLE

    return boto3.Session(
        profile_name=AWS_PROFILE,
        region_name=AWS_REGION,
    )


def get_llm(max_tokens: int | None = None) -> ChatBedrockConverse:
    session = _create_boto3_session()

    bedrock_client = session.client(
        "bedrock-runtime",
        region_name=AWS_REGION,
        verify=False,
        config=BotoConfig(
            retries={"max_attempts": 3, "mode": "adaptive"},
            read_timeout=CONFIG["llm"]["read_timeout_seconds"],
            connect_timeout=10,
        ),
    )

    return ChatBedrockConverse(
        model=MODEL_ID,
        region_name=AWS_REGION,
        client=bedrock_client,
        temperature=CONFIG["llm"]["temperature"],
        max_tokens=max_tokens or CONFIG["llm"]["max_tokens"],
    )
