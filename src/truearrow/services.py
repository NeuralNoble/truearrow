"""Which outside services does the code talk to? Known by the lines that set them up, never by guessing from a name.

Each entry: the kind of block it makes (see kinds.py), the name readers know it by, and what such a line looks like.
Some services are in here under several spellings, for the libraries of Python and of TypeScript or JavaScript.
"""
from __future__ import annotations

import re

_aws = lambda py, js, old="": (rf"""(client|resource)\(\s*(service_name\s*=\s*)?["'](?:{py})["']|aws-sdk/(client|lib)-({js})\b""" + (rf"|\bAWS\.{old}\b|\bnew {old}\(" if old else ""))
CATALOG = [
    ("function", "Lambda", _aws("lambda", "lambda", "Lambda") + r"|def lambda_handler\b|aws_lambda_powertools|\bAPIGatewayProxy(Event|Handler)|from ['\"]aws-lambda['\"]"),
    ("function", "Cloud Functions", r"functions_framework|firebase-functions|firebase_functions|@google-cloud/functions"),
    ("function", "Azure Functions", r"azure\.functions|@azure/functions"),
    ("server", "ECS", _aws("ecs", "ecs", "ECS")),
    ("server", "EC2", _aws("ec2", "ec2", "EC2")),
    ("server", "Cloud Run", r"google\.cloud import run|@google-cloud/run\b"),
    ("server", "Docker", r"^\s*import docker\b|from docker\b|docker\.from_env|['\"]dockerode['\"]"),
    ("server", "Kubernetes", r"from kubernetes\b|^\s*import kubernetes\b|@kubernetes/client-node"),
    ("storage", "S3", _aws("s3", "s3|s3-request-presigner|storage", "S3") + r"|\bS3Client\("),
    ("storage", "Cloud Storage", r"google\.cloud import (\w+, )*storage\b|google\.cloud\.storage|@google-cloud/storage"),
    ("storage", "Blob Storage", r"azure\.storage\.blob|@azure/storage-blob"),
    ("storage", "R2", r"\bR2Bucket\b"),
    ("storage", "MinIO", r"from minio\b|import minio\b|['\"]minio['\"]"),
    ("database", "DynamoDB", _aws("dynamodb", "dynamodb", "DynamoDB") + r"|\bDocumentClient\("),
    ("database", "RDS", _aws("rds-data|rds", "rds-data|rds", "RDS")),
    ("database", "Redshift", _aws("redshift-data|redshift", "redshift-data|redshift")),
    ("database", "Firestore", r"google\.cloud import (\w+, )*firestore\b|firebase_admin import (\w+, )*firestore|@google-cloud/firestore|firebase(-admin)?/firestore"),
    ("database", "BigQuery", r"google\.cloud import (\w+, )*bigquery\b|@google-cloud/bigquery"),
    ("database", "Cosmos DB", r"azure\.cosmos|@azure/cosmos"),
    ("database", "PostgreSQL", r"\b(import|from) (psycopg2?|asyncpg)\b|(from|require\()\s*['\"](pg|postgres)['\"]"),
    ("database", "MySQL", r"\b(import|from) (pymysql|MySQLdb|aiomysql|mysql\.connector)\b|['\"]mysql2?(/promise)?['\"]"),
    ("database", "MongoDB", r"\b(import|from) (pymongo|motor)\b|(from|require\()\s*['\"](mongodb|mongoose)['\"]"),
    ("database", "Redis", r"\b(import|from) (redis|aioredis)\b|(from|require\()\s*['\"](ioredis|redis|@upstash/redis)['\"]"),
    ("database", "Elasticsearch", r"\b(import|from) (elasticsearch|opensearchpy)\b|['\"]@(elastic/elasticsearch|opensearch-project/opensearch)['\"]"),
    ("database", "Supabase", r"\b(import|from) supabase\b|['\"]@supabase/supabase-js['\"]"),
    ("database", "SQLite", r"\b(import|from) (sqlite3|aiosqlite)\b|['\"](better-sqlite3|sqlite3|node:sqlite)['\"]"),
    ("queue", "SQS", _aws("sqs", "sqs", "SQS")),
    ("queue", "SNS", _aws("sns", "sns", "SNS")),
    ("queue", "EventBridge", _aws("events", "eventbridge", "EventBridge")),
    ("queue", "Kinesis", _aws("kinesis|firehose", "kinesis|firehose", "Kinesis")),
    ("queue", "Pub/Sub", r"google\.cloud import (\w+, )*pubsub(_v1)?\b|@google-cloud/pubsub"),
    ("queue", "Service Bus", r"azure\.servicebus|@azure/service-bus"),
    ("queue", "Kafka", r"\b(import|from) (kafka|aiokafka|confluent_kafka)\b|['\"]kafkajs['\"]"),
    ("queue", "RabbitMQ", r"\b(import|from) (pika|aio_pika)\b|['\"]amqplib['\"]"),
    ("queue", "Celery", r"\b(import|from) celery\b"),
    ("queue", "BullMQ", r"['\"](bullmq|bull)['\"]"),
    ("api", "API Gateway", _aws("apigateway(v2|managementapi)?", "apigateway|apigatewayv2|apigatewaymanagementapi", "APIGateway") + r"|\bAPIGateway(Rest|Http)Resolver\b|\bAPIGatewayProxyEvent(V2)?\b|[\"\'\.]requestContext\b"),
    ("timer", "EventBridge Scheduler", _aws("scheduler", "scheduler", "Scheduler")),
    ("timer", "Cloud Scheduler", r"google\.cloud import (\w+, )*scheduler(_v1)?\b|@google-cloud/scheduler"),
    ("login", "Cognito", _aws("cognito-idp|cognito-identity", "cognito-identity-provider|cognito-identity", "CognitoIdentityServiceProvider") + r"|amazon-cognito-identity-js|aws-jwt-verify|\bcognitojwt\b|cognito-idp\."),
    ("login", "Auth0", r"\b(import|from) auth0\b|['\"](auth0|@auth0/[\w-]+)['\"]"),
    ("login", "Firebase Auth", r"firebase_admin import (\w+, )*auth\b|firebase(-admin)?/auth"),
    ("login", "Clerk", r"['\"]@clerk/[\w-]+['\"]|\bclerk_backend_api\b"),
    ("login", "Okta", r"['\"]@okta/[\w-]+['\"]|\b(import|from) okta\b"),
    ("secrets", "Secrets Manager", _aws("secretsmanager", "secrets-manager", "SecretsManager")),
    ("secrets", "Parameter Store", _aws("ssm", "ssm", "SSM")),
    ("secrets", "Secret Manager", r"google\.cloud import (\w+, )*secretmanager(_v1)?\b|@google-cloud/secret-manager"),
    ("secrets", "Key Vault", r"azure\.keyvault|@azure/keyvault-secrets"),
    ("secrets", "Vault", r"\b(import|from) hvac\b|['\"]node-vault['\"]"),
    ("service", "SES", _aws("sesv?2?", "sesv?2?", "SES")),
    ("service", "Stripe", r"\b(import|from) stripe\b|(from|require\()\s*['\"]stripe['\"]"),
    ("service", "Twilio", r"\b(import|from) twilio\b|['\"]twilio['\"]"),
    ("service", "SendGrid", r"\b(import|from) sendgrid\b|['\"]@sendgrid/mail['\"]"),
]
CATALOG = [(k, n, re.compile(p)) for k, n, p in CATALOG]
# a word that every such line has one of, so that most of a large repo is passed over quickly
GATE = re.compile(r"client\(|resource\(|aws|AWS|lambda_handler|APIGateway|requestContext|firebase|google|azure|docker|kubernetes|S3|R2Bucket|minio|dynamodb|DynamoDB|DocumentClient|psycopg|asyncpg|"
                  r"['\"]pg['\"]|['\"]postgres['\"]|mysql|MySQL|mongo|motor|redis|elastic|opensearch|supabase|sqlite|SQS|SNS|EventBridge|Kinesis|kafka|pika|amqplib|celery|bull|"
                  r"cognito|Cognito|auth0|clerk|okta|Secrets|SSM|hvac|vault|SES|RDS|EC2|ECS|Lambda|Scheduler|stripe|twilio|sendgrid|functions_framework")


def scan(text):
    """[(name, line)] for one file. Runs while the repo is read, in the worker processes."""
    if not GATE.search(text):
        return []
    return [(name, n) for n, t in enumerate(text.splitlines(), 1) if len(t) < 400 and GATE.search(t) and not re.match(r"\s*(#|//|\*|/\*)", t)
            for _, name, p in CATALOG if p.search(t)]


def found(index):
    """name -> (kind, [(file, line), ...]) for every service that a line of the repo sets up. Read once."""
    if not hasattr(index, "_services"):
        kinds, out = {name: kind for kind, name, _ in CATALOG}, {}
        rows = index.services if index.services is not None else {rel: scan("\n".join(index.text(rel))) for rel in index.branches}
        for rel in sorted(rows):
            for name, n in rows[rel]:
                out.setdefault(name, (kinds[name], []))[1].append((rel, n))
        index._services = out
    return index._services


def named(index, words, kind):
    """The service that a block's real name ("S3: uploads") speaks of, with the lines that set it up, or None."""
    for name, (k, at) in sorted(found(index).items(), key=lambda x: -len(x[0])):
        if k == kind and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", words, re.I):
            return name, at
    return None
