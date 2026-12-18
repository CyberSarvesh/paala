"""WO-07: one farmer's answer in Hindi, spoken by Polly, updated after a power cut."""
from botocore.exceptions import ClientError

from paala_api import api, service
from paala_api.messages import NAMES_HI, message
from paala_api.voice import Voice

NIGHT = "2023-01-15"
CUT = {"type": "power_cut", "start_min": 300, "end_min": 390}
PROPS = {"farmer": "Om Prakash (fictional)", "crop": "potato"}


def entry(status, start=None, end=None):
    return {"status": status, "start_min": start, "end_min": end}


def test_scheduled_message_has_name_crop_time_and_pumping_minutes():
    text = message(entry("SCHEDULED", 270, 450), PROPS, [[0, 300], [390, 750]])
    assert text == ("ओम प्रकाश जी, आज रात आपके आलू के खेत में पाला पड़ने का खतरा है। "
                    "आपकी पानी की बारी रात 10:30 बजे है। आपको 90 मिनट मिलेंगे।")


def test_clock_words_follow_the_time_of_night():
    said = [message(entry("SCHEDULED", t, t + 60), PROPS, [[0, 750]]) for t in (30, 362, 600)]
    assert [w for s, w in zip(said, ("शाम 6:30", "रात 12:02", "सुबह 4:00")) if w in s] == ["शाम 6:30", "रात 12:02", "सुबह 4:00"]


def test_a_turn_moved_by_a_power_cut_says_so():
    text = message(entry("SCHEDULED", 452, 540), PROPS, [[0, 750]], previous=entry("SCHEDULED", 362, 450))
    assert text == "ओम प्रकाश जी, बिजली जाने से समय बदल गया है। आपकी नई बारी रात 1:32 बजे है।"


def test_cover_safe_and_done():
    assert "ढक दीजिए" in message(entry("COVER"), PROPS, [])
    assert "कुछ करने की ज़रूरत नहीं" in message(entry("SAFE"), PROPS, [])
    assert "पानी लग चुका है" in message(entry("DONE", 0, 60), PROPS, [])


def test_every_village_farmer_has_a_hindi_name():
    from paala_api import villages

    assert {f["farmer"].removesuffix(" (fictional)") for f in villages.fields("kotputli")} <= set(NAMES_HI)


def test_field_answer_carries_the_message_and_audio(store):
    said = []
    voice = lambda text: said.append(text) or "https://audio.example/a.mp3"
    village = "sim-m2-x0a1b2c3d"
    before = service.get_field(store, village, "F21", NIGHT, voice=voice)["field"]
    service.add_event(store, village, NIGHT, CUT)
    after = service.get_field(store, village, "F21", NIGHT, voice=voice)["field"]
    assert after["audio_url"] == "https://audio.example/a.mp3"
    assert [before["message_hi"], after["message_hi"]] == said
    assert "पानी की बारी" in before["message_hi"] and "नई बारी" in after["message_hi"]


def test_field_answer_without_a_voice_still_has_text(store):
    got = api.dispatch({"routeKey": "GET /villages/{id}/fields/{field_id}",
                        "pathParameters": {"id": "demo", "field_id": "F01"}}, store)
    assert got["statusCode"] == 200 and "message_hi" in got["body"]


class Aws:
    """S3 and Polly, only the calls Voice makes."""

    def __init__(self, bad_engines=()):
        self.objects, self.spoken, self.bad = {}, [], bad_engines

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body

    def synthesize_speech(self, Text, VoiceId, Engine, LanguageCode, OutputFormat):
        if Engine in self.bad:
            raise ClientError({"Error": {"Code": "EngineNotSupportedException"}}, "SynthesizeSpeech")
        self.spoken.append((Text, VoiceId, Engine))
        return {"AudioStream": __import__("io").BytesIO(b"mp3")}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://s3/{Params['Key']}?e={ExpiresIn}"


def test_each_line_is_spoken_once_and_then_reused():
    aws = Aws()
    voice = Voice(aws, aws, "b")
    assert voice("नमस्ते") == voice("नमस्ते") and voice("नमस्ते").startswith("https://s3/audio/")
    assert aws.spoken == [("नमस्ते", "Kajal", "neural")]


def test_voice_falls_back_then_gives_up_quietly():
    aws = Aws(bad_engines=("neural",))
    assert Voice(aws, aws, "b")("क") and aws.spoken == [("क", "Aditi", "standard")]
    aws = Aws(bad_engines=("neural", "standard"))
    assert Voice(aws, aws, "b")("क") is None
