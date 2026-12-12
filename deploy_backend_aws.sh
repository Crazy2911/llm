#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# KutumbOS One-Command AWS ECR Push Script (for Amazon ECS Express Mode)
# Do NOT use AWS App Runner (closed to new accounts). Deploy the pushed image
# directly into Amazon ECS Express Mode + AWS Amplify Hosting.
# =============================================================================

AWS_REGION="${AWS_REGION:-ap-southeast-2}"
REPO_NAME="${ECR_REPO_NAME:-kutumbos-backend}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking AWS CLI authentication..."
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
echo "    AWS Account: ${ACCOUNT_ID} | Region: ${AWS_REGION}"

echo "==> Ensuring Amazon ECR repository '${REPO_NAME}' exists..."
aws ecr describe-repositories --repository-names "${REPO_NAME}" --region "${AWS_REGION}" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "${REPO_NAME}" --region "${AWS_REGION}" >/dev/null

ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
IMAGE_URI="${ECR_REGISTRY}/${REPO_NAME}:${IMAGE_TAG}"

echo "==> Building linux/amd64 Docker image for Amazon ECS Express Mode..."
docker build --platform linux/amd64 -t "${REPO_NAME}:${IMAGE_TAG}" "${ROOT_DIR}/backend"

echo "==> Logging into Amazon ECR..."
aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REGISTRY}"

echo "==> Tagging & pushing ${IMAGE_URI}..."
docker tag "${REPO_NAME}:${IMAGE_TAG}" "${IMAGE_URI}"
docker push "${IMAGE_URI}"

cat <<EOF

===============================================================================
  PUSH COMPLETE — READY FOR AMAZON ECS EXPRESS MODE & AWS AMPLIFY HOSTING
===============================================================================

ECR Image URI:
  ${IMAGE_URI}

1) Amazon ECS Express Mode Service Settings:
   - Container Image URI : ${IMAGE_URI}
   - Container Port      : 8000
   - Health Check Path   : /health
   - Required Env Vars   :
       USE_AWS=true
       DEMO_RESILIENCE_MODE=true
       AWS_REGION=${AWS_REGION}
       AWS_BEDROCK_REGION=${AWS_REGION}
       AWS_LUMA_REGION=us-west-2
       BEDROCK_DEEP_MODEL_ID=us.amazon.nova-pro-v1:0
       AWS_S3_BUCKET=<your-s3-bucket>
       SNS_TOPIC_ARN=<your-confirmed-sns-email-topic-arn>
       ALLOWED_ORIGINS=http://localhost:3000,https://<your-branch>.<app-id>.amplifyapp.com
     Optional Env Vars   :
       HF_TOKEN=<your-huggingface-token>
       TELEGRAM_BOT_TOKEN=<optional-telegram-bot-token>
       TELEGRAM_CHAT_ID=<optional-telegram-chat-id>
       BEDROCK_GUARDRAIL_ID=<optional-guardrail-id>

2) AWS Amplify Hosting Settings (root /amplify.yml auto-detected):
   - Environment Variable:
       NEXT_PUBLIC_API_URL=https://<your-ecs-express-alb-https-url>

===============================================================================
EOF
