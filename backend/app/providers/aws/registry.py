from __future__ import annotations

from app.providers.aws.bedrock import AwsBedrockLLMProvider, AwsStabilityImageProvider
from app.providers.aws.polly import AwsPollyTTSProvider
from app.providers.aws.storage_notify import (
    AwsDynamoDBStoreProvider,
    AwsS3BlobProvider,
    AwsSNSNotifyProvider,
)
from app.providers.aws.textract import AwsTextractOCRProvider
from app.providers.aws.transcribe import AwsTranscribeSTTProvider
from app.providers.factory import ProviderBundle


def attach_aws_providers(bundle: ProviderBundle) -> None:
    """Attach all AWS cloud providers (non-retired 2026 models) onto ProviderBundle when USE_AWS=true."""
    s3 = AwsS3BlobProvider()
    bundle.aws_llm = AwsBedrockLLMProvider()
    bundle.aws_image_gen = AwsStabilityImageProvider()
    bundle.aws_stt = AwsTranscribeSTTProvider()
    bundle.aws_tts = AwsPollyTTSProvider(blob_provider=s3)
    bundle.aws_ocr = AwsTextractOCRProvider()
    bundle.aws_blob = s3
    bundle.aws_store = AwsDynamoDBStoreProvider()
    bundle.aws_notify = AwsSNSNotifyProvider()
