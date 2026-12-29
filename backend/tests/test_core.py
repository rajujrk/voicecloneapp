"""Fast checks that need no models: python -m pytest"""
from types import SimpleNamespace

import numpy as np
import pytest

from kural import download, dub, expressions, hardware, media, sing, stt, synth, tags, tamil


def spoken(text, lang="en", limit=260):
    return [(c.text, c.mood) for c in tags.parse(text, lang, limit) if c.text]


def test_mood_lasts_until_neutral_or_new_paragraph():
    assert spoken("[happy] One. Two. [neutral] Three.\n[angry] Four.\nFive.") == [
        ("One. Two.", "happy"), ("Three.", None), ("Four.", "angry"), ("Five.", None)]


def test_sounds_are_kept_for_english_and_dropped_elsewhere():
    assert spoken("Well [laugh] yes.") == [("Well [laugh] yes.", None)]
    assert spoken("Bon [laugh] oui.", "fr") == [("Bon  oui.", None)]


def test_pause_sets_silence():
    chunks = tags.parse("One.[pause 2] Two.", "en", 260)
    assert chunks[0].pause == 2 and len(chunks) == 2


def test_long_text_is_split_without_losing_words():
    text = "A fairly long sentence, with a comma or two, that keeps on going for a while. " * 12
    chunks = tags.parse(text, "en", 100)
    assert all(len(c.text) <= 100 for c in chunks)
    assert " ".join(c.text for c in chunks).split() == text.split()


def test_chinese_without_spaces_is_split():
    text = "今天天气很好" * 60
    chunks = tags.parse(text, "zh", 100)
    assert "".join(c.text for c in chunks) == text and max(len(c.text) for c in chunks) <= 100


def test_decimals_do_not_end_a_sentence():
    assert tags.sentences("It is 3.5 km. Go.") == ["It is 3.5 km.", " Go."]


def test_suggestions_keep_paragraphs_and_manual_tags():
    sents = tags.sentences("We won! Fine.\n\n[sigh] Oh no. Ha!")
    scores = [{"joy": .9}, {}, {"anger": .9}, {"amusement": .7}]
    assert tags.place(sents, scores, "en", .5) == "[happy] We won! [neutral] Fine.\n\n[sigh] Oh no. [chuckle] Ha!"


def test_warnings():
    assert any("yodel" in w for w in synth.warnings_for("Hi [yodel]", "en"))
    assert any("Tamil script" in w for w in synth.warnings_for("வணக்கம் Cloud", "ta"))
    assert synth.warnings_for("[happy] Hi [pause 1]", "en") == []


@pytest.mark.parametrize("n,words", [(0, "பூஜ்யம்"), (15, "பதினைந்து"), (25, "இருபத்தி ஐந்து"), (100, "நூறு"),
                                     (2026, "இரண்டு ஆயிரத்தி இருபத்தி ஆறு"), (100000, "ஒரு லட்சம்")])
def test_tamil_numbers(n, words):
    assert tamil.number(n) == words


def test_every_tamil_number_can_be_spelled():
    for n in [*range(2000), 99_999, 123_456, 98_765_432]:
        assert tamil.number(n)


def test_lines_break_at_sentences_and_pauses():
    def w(word, a, b):
        return SimpleNamespace(word=word, start=a, end=b)
    lines = stt.split_lines([w(" Hello", 0, .6), w(" there.", .6, 1.2), w(" How", 1.3, 1.5), w(" are", 1.5, 1.7), w(" you", 3, 3.3)])
    assert [x["text"] for x in lines] == ["Hello there.", "How are", "you"]


def test_a_stranded_first_word_joins_its_sentence():
    def w(word, a, b):
        return SimpleNamespace(word=word, start=a, end=b)
    lines = stt.split_lines([w(" Yes.", 0, 1.2), w(" Who", 1.4, 1.7), w(" could", 4, 4.3), w(" sleep?", 4.3, 5)])
    assert [(x["start"], x["text"]) for x in lines] == [(0, "Yes."), (3.75, "Who could sleep?")]


def test_subtitles():
    seg = [{"start": 3661.5, "end": 3662, "text": "Hi"}]
    assert stt.export(seg, "srt") == "1\n01:01:01,500 --> 01:01:02,000\nHi\n"
    assert stt.export(seg, "vtt").startswith("WEBVTT\n\n01:01:01.500")


def test_dub_pieces_stay_short_and_in_place():
    out = dub.pieces([(0, 2), (2.3, 5), (9, 50)])
    assert out[0] == (0, 5) and all(b - a <= dub.MAX_PIECE for a, b in out) and out[-1][1] == 50


def test_audio_round_trip(tmp_path):
    x = (0.3 * np.sin(np.arange(24000) * 0.05)).astype(np.float32)
    media.write_mp3(tmp_path / "a.mp3", x)
    info = media.probe(tmp_path / "a.mp3")
    assert info["kind"] == "audio" and abs(info["duration"] - 1) < 0.1
    assert abs(len(media.tempo(x, 1.25)) / 24000 - 0.8) < 0.05


def test_not_media(tmp_path):
    (tmp_path / "x.mp3").write_text("hello")
    with pytest.raises(media.MediaError):
        media.probe(tmp_path / "x.mp3")


@pytest.mark.parametrize("ram,english,stt_en,stt_other", [
    (4, "nano", "small", "small"),
    (8, "nano", "large-v3-turbo", "large-v3-turbo"),
    (16, "turbo", "large-v3-turbo", "large-v3"),
    (64, "turbo", "large-v3-turbo", "large-v3"),
])
def test_models_follow_memory(ram, english, stt_en, stt_other):
    room = hardware.budget(ram)
    assert hardware.english_model(room) == english
    assert hardware.transcription_model(room, "en") == stt_en
    assert hardware.transcription_model(room, "ta") == stt_other
    assert {english, stt_en, stt_other} <= set(download.wanted(room, False)) <= set(download.MODELS)


def test_more_memory_keeps_more_models():
    loaded = ["turbo", "whisper:large-v3-turbo", "vc"]
    assert hardware.to_unload(loaded, "mtl", hardware.budget(64), 40) == []
    assert hardware.to_unload(loaded, "mtl", hardware.budget(20), 12) == ["turbo"]
    assert hardware.to_unload(["turbo"], "mtl", hardware.budget(8), 3) == ["turbo"]


def test_busy_computer_unloads_even_when_memory_is_large():
    assert hardware.to_unload(["turbo", "vc"], "mtl", hardware.budget(64), 2) == ["turbo"]


def test_result_links_cannot_be_changed():
    from kural import agents
    good = agents._sign("speech", "a", 100)
    assert good == agents._sign("speech", "a", 100)
    assert len({good, agents._sign("take", "a", 100), agents._sign("speech", "b", 100), agents._sign("speech", "a", 101)}) == 4


def test_agent_tools():
    import asyncio

    import kural_mcp
    tools = asyncio.run(kural_mcp.build(lambda: "", lambda ctx: "").list_tools())
    assert {t.name for t in tools} == {"list_voices", "speak", "transcribe", "dub", "check_job"}
    assert all(t.description for t in tools)


def _tone(hz, seconds=1.0):
    t = np.arange(int(24000 * seconds)) / 24000
    return sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 8)).astype(np.float32) * 0.2


def test_singing_is_put_back_on_the_notes():
    song = np.concatenate([_tone(220), _tone(262)])
    off = np.concatenate([_tone(240), _tone(240)])  # what the voice model might give: the wrong notes
    result = sing.notes(sing.retune(off, sing.notes(song)))
    for a, b, hz in ((30, 170, 220), (230, 370, 262)):
        assert abs(1200 * np.log2(np.median(result[a:b]) / hz)) < 25


@pytest.mark.parametrize("sung,speaks,octaves", [(200, 130, 0), (440, 110, -1), (110, 220, 1), (0, 120, 0)])
def test_melody_moves_by_whole_octaves(sung, speaks, octaves):
    assert sing.octave(np.array([sung] * 5, dtype=float), speaks) == octaves


def test_split_parts_make_the_song_again(tmp_path):
    import soundfile as sf
    rng = np.random.default_rng(0)
    a, b = (0.2 * rng.random((44100, 2)).astype(np.float32) for _ in range(2))
    sf.write(tmp_path / "v.wav", a, 44100, subtype="FLOAT")
    sf.write(tmp_path / "m.wav", b, 44100, subtype="FLOAT")
    assert np.allclose(sing.mix(tmp_path / "v.wav", tmp_path / "m.wav", 1, 1), (a + b).T, atol=1e-6)
    assert np.allclose(sing.mix(tmp_path / "v.wav", tmp_path / "m.wav", 0, 1), b.T, atol=1e-6)


def test_whispering_has_no_pitch():
    t = np.arange(16000) / 16000
    voiced = (0.3 * np.sign(np.sin(2 * np.pi * 130 * t))).astype(np.float32)
    hiss = (0.1 * np.random.default_rng(0).normal(size=16000)).astype(np.float32)
    assert expressions.voiced_share(voiced) > 0.6 and expressions.voiced_share(hiss) < expressions.WHISPER_VOICED


def test_pauses_between_lines():
    at = lambda a, b: {"start": a, "end": b, "text": "x"}  # noqa: E731
    assert expressions.pause_after(at(0, 1), at(2.6, 3)) == " [pause 1.5]"
    assert expressions.pause_after(at(0, 1), at(1.5, 3)) == "" and expressions.pause_after(at(0, 1), None) == ""


def test_exports_leave_tags_out_unless_asked():
    seg = [{"start": 0, "end": 1, "text": "[happy] Hi. [pause 1]"}]
    assert stt.export(seg, "txt") == "Hi.\n" and stt.export(seg, "txt", True) == "[happy] Hi. [pause 1]\n"
    assert "[" not in stt.export(seg, "srt", True)


def test_sounds_go_between_the_right_words():
    lines = [{"start": 1, "end": 2, "text": "Oh well.", "words": [(1, 1.4, " Oh"), (1.5, 2, " well.")]},
             {"start": 4, "end": 5, "text": "Fine then.", "words": [(2.5, 4.3, " Fine"), (4.6, 5, " then.")]}]
    texts, busy = expressions.place_sounds(lines, [(0.2, "cough"), (3.0, "laugh"), (4.45, "sigh")])
    assert texts == ["[cough] Oh well. [laugh]", "Fine [sigh] then."] and busy == [1.0, 0.0]
    assert expressions.place_sounds(lines, []) == (["Oh well.", "Fine then."], [0.0, 0.0])


def test_neighbouring_windows_give_one_sound(monkeypatch):
    from kural import sounds
    rows = np.zeros((40, 527))
    rows[10:14, 16] = 0.2
    rows[30, 47] = 0.9
    calls = iter([rows[i: i + 16] for i in range(0, 40, 16)])
    monkeypatch.setattr(sounds, "scores", lambda m, w: next(calls)[: len(w)])
    found = sounds.find(None, np.zeros(int(32000 * 9.0), dtype=np.float32))
    assert [t for _, t in found] == ["laugh", "cough"] and abs(found[0][0] - 2.875) < 0.01
