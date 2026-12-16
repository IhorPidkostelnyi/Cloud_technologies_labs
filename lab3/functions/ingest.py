import json
import logging
import os
from functools import cache

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from contract import InvalidRequest, authorized, measurement, parse_body, response

logger = logging.getLogger()
logger.setLevel(logging.INFO)


@cache
def sqs_client():
    return boto3.client("sqs")


def handler(event, context):
    if not authorized(event):
        return response(403, {"error": "Invalid or missing x-api-key"})
    try:
        reading = measurement(parse_body(event))
    except InvalidRequest as error:
        return response(400, {"error": str(error)})
    try:
        message = sqs_client().send_message(
            QueueUrl=os.environ["QUEUE_URL"],
            MessageBody=json.dumps(reading, ensure_ascii=False, separators=(",", ":")),
        )
    except ClientError as error:
        code = error.response["Error"]["Code"]
        logger.warning("Ingest AWS error operation=%s code=%s", error.operation_name, code)
        return response(503, {"error": "Ingestion temporarily unavailable"})
    except BotoCoreError as error:
        logger.warning("Ingest AWS client error type=%s", type(error).__name__)
        return response(503, {"error": "Ingestion temporarily unavailable"})
    return response(202, {"message_id": message["MessageId"]})
