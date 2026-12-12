"""Bedrock Knowledge Base의 대응 문서 검색. Retrieve만 사용한다."""

from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from mcp.server.mcpserver.exceptions import ToolError

from app.config import get_settings
from app.stores.http import unavailable


@lru_cache
def _client() -> Any:
    settings = get_settings()
    timeout = settings.store_timeout_seconds
    return boto3.client(
        "bedrock-agent-runtime",
        region_name=settings.kb_region,
        config=Config(connect_timeout=5, read_timeout=timeout, retries={"total_max_attempts": 2}),
    )


def search(query: str, limit: int) -> list[dict[str, Any]]:
    settings = get_settings()
    if not settings.kb_id:
        raise ToolError("KB_ID가 설정되지 않아 대응 문서를 검색할 수 없습니다. 문서가 없다는 뜻이 아닙니다.")
    try:
        response = _client().retrieve(
            knowledgeBaseId=settings.kb_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": limit}},
        )
    except ClientError as exc:
        # 계정 ID와 ARN이 든 원문 대신 오류 코드만 알린다
        raise unavailable(f"Bedrock KB(대응 문서, {exc.response['Error']['Code']})") from exc
    except BotoCoreError as exc:
        raise unavailable("Bedrock KB(대응 문서)") from exc
    return [
        {
            "document": result["location"]["s3Location"]["uri"].rsplit("/", 1)[-1],
            "excerpt": result["content"]["text"],
            "score": round(result.get("score", 0.0), 2),
        }
        for result in response["retrievalResults"]
    ]
