"""Hindi speech with Amazon Polly. Each line is spoken once, kept in S3 and reused.

Returns None when anything fails: the farmer page still shows the text.
"""
import hashlib
import logging

from botocore.exceptions import ClientError

from planner import config

log = logging.getLogger()
VOICES = [(config.get("backend", "polly_voice"), config.get("backend", "polly_engine")),
          ("Aditi", "standard")]   # fallback if the first voice is not offered in the region
URL_SECONDS = config.get("backend", "audio_url_seconds")


class Voice:
    def __init__(self, polly, s3, bucket):
        self.polly, self.s3, self.bucket = polly, s3, bucket

    def __call__(self, text):
        try:
            key = f"audio/{hashlib.sha256((VOICES[0][0] + text).encode('utf-8')).hexdigest()[:32]}.mp3"
            try:
                self.s3.head_object(Bucket=self.bucket, Key=key)
            except ClientError:
                self.s3.put_object(Bucket=self.bucket, Key=key, Body=self._speak(text), ContentType="audio/mpeg")
            return self.s3.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": key},
                                                  ExpiresIn=URL_SECONDS)
        except Exception:
            log.exception("could not make the voice clip")
            return None

    def _speak(self, text):
        for i, (voice, engine) in enumerate(VOICES):
            try:
                out = self.polly.synthesize_speech(Text=text, VoiceId=voice, Engine=engine,
                                                   LanguageCode="hi-IN", OutputFormat="mp3")
                return out["AudioStream"].read()
            except ClientError:
                if i == len(VOICES) - 1:
                    raise
