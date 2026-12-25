import boto3

s3 = boto3.client("s3")
API_KEY = "sk-test-0123456789abcdef01"


def lambda_handler(event, context):
    body = event["body"]
    save(body)
    total(body)
    return {"statusCode": 200}


def save(body):
    s3.put_object(Bucket="uploads", Key="a.csv", Body=body)
    notify(body, api_key="hunter2hunter2")


def notify(body, api_key):
    print(body)
