# User guide

## 1. Add a voice

![Recording a voice](images/record.png)

1. Open **Voices**, then **Add a voice**.
2. Choose **Read aloud** and pick your **Microphone** from the list. Say something: the bar and the kolam should move. Then pick the language you will read in, and press **Start recording**. Read the text on screen. You can finish after 30 seconds, and it stops by itself at 60.
   Or choose **Upload a recording** and pick any audio or video file with one person speaking.
3. Kural checks the length, background noise and loudness, and tells you what to improve.
4. Listen to it. Choose **Retake** as often as you like.
5. Give it a name, confirm that you may use the voice, and press **Save voice**.

The voice is ready at once. A short sample is then made in the background, along with a score for how closely it matches your recording.

Plugged in a microphone and it is not in the list? Press the round arrow next to the list to look again.

Kural remembers the microphone you chose. If it is unplugged next time, the system default is used instead.

**For a closer match**
- Use a quiet room with soft furniture, and stay a hand's width or two from the microphone.
- Speak the way you want the voice to sound. A lively reading gives a lively voice.
- Record in the language you will use most.

Kural does not spend hours training. It copies the voice directly from the recording, so the quality of those 30 to 60 seconds matters more than anything else.

## 2. Speak

![Writing speech with tags](images/speak.png)

Pick a voice, choose the language, write your text, and press **Generate speech**. Every version is kept in the list below, so you can compare them. **Export MP3** saves one.

Pressing Generate again with the same text gives a slightly different reading. That is how you retake.

### Expression tags

| Tags | What they do | Languages |
|---|---|---|
| `[laugh]` `[chuckle]` `[sigh]` `[gasp]` `[cough]` `[groan]` `[sniff]` `[shush]` `[clear throat]` | Make that sound, at that point | English |
| `[happy]` `[surprised]` `[angry]` `[fear]` `[crying]` `[whispering]` `[sarcastic]` `[dramatic]` `[narration]` `[advertisement]` | Colour everything after the tag, until another mood, `[neutral]`, or the end of the paragraph | All except Tamil |
| `[pause]` `[pause 1.5]` | Silence, in seconds, up to 10 | All |

**By hand:** put the cursor where you want the tag and select it from the bar, or type it.

**With AI:** press **Suggest tags with AI**. A model on your computer reads each sentence and adds a tag where the emotion is clear. *How many* controls how sure it has to be. Sentences you tagged yourself are left alone, and **Undo tags** takes it back. Tick **Always do this when I generate** to make it automatic.

Tags guide the voice rather than command it. If one is ignored, generate again, or use the **Best** quality.

### Languages

English sounds most natural. French, German, Italian, Korean and Chinese use a second model. Tamil works in two steps, a Tamil speech model followed by conversion to your voice, so it is clear but flatter. In Tamil, numbers are read out, but English letters are skipped: write *Cloud* as *கிளவுட்*.

## 3. Speech to text

Open **Transcribe** and choose the language that is spoken. Then either **Upload a file**, audio or video, or choose **Speak** and talk into your microphone for up to 30 minutes.

**Mark expressions with tags** adds the same tags that Speak uses:

| Tag | Where it comes from |
|---|---|
| `[pause 1.5]` | Measured from the silence in the recording |
| `[whispering]` | Heard in the recording |
| `[laugh]` `[sigh]` `[cough]` `[clear throat]` | Heard in the recording. English only |
| `[happy]` `[angry]` `[fear]` `[crying]` | Read from the words, when the emotion is clear. `[crying]` also stands for sadness |

About three in four of these sounds are found, and now and then a loud breath is taken for a sigh, so read the text through and fix what is off. Gasps, sniffs and groans are not detected; add those yourself. In Tamil only pauses are marked, because Tamil voices do not follow moods.

When it is done:

- Select a time to hear that line. Edit any line, tags included. Changes are saved when you leave it.
- **Copy with tags** or **Copy text only**.
- Export text, with or without tags, or SRT and VTT subtitles, which never have tags.
- Under **Hear it in a cloned voice**, choose a voice and press **Speak this text** to test the text and its tags.

## 4. Dub

![Dubbing a video](images/dub.png)

Choose a video or audio file, then a voice, then how to dub:

- **Keep the performance.** The same words, timing and emotion, in the cloned voice. This works for any language and is the best first choice. If several people speak, they all get the same voice.
- **Speak from a script.** Press **Write the script** to get the lines with their times. Edit them, or replace them with a translation and set *Language to speak*. The voice then reads each line in its place, slightly faster if it needs to fit. Kural does not translate for you.

Leave **Keep music and background sound** on when there is music or noise behind the voice.

Press **Make the first take**, then compare it with the original. Each retake is added next to the earlier ones. With a script, **Retake line** speaks a single line again and keeps the rest. When you are happy, use **Export video** or **Export MP3**.

## 5. Music

1. Open **Music** and choose a song in any common format. Kural splits it into vocal and music.
2. Play them together, and set the level of each. Set Vocal to 0% for karaoke.
3. To sing it in your voice, choose a cloned voice and press **Sing the vocal**. The words, timing and melody stay the same.
4. Compare the takes with the original. Switching while it plays carries on from the same moment.
5. Export the whole song, the vocal only, or the music only, as MP3 or WAV. The whole song uses the levels you set.

**Pitch:** *Automatic* moves the melody by whole octaves into the range of your voice, so it stays in tune with the music. This matters most for sounding like you: a deep voice pushed up to the notes of a high singer sounds like someone else. Choose *As in the song* if you prefer the original height.

**Time:** Kural puts quality first here. A whole song takes several minutes with a graphics chip, and hours without one. You can use other apps meanwhile.

**Language:** the singing model follows sounds, not a list of languages, so Tamil and other languages work the same way.

One clear lead singer works best. Harmonies all become the same voice, and strong echo or effects make it rough. If you did not write the song, check that you may use it before you publish the result.

## 6. Agents

Let AI agents use your cloned voices. See [AI agents](AGENTS.md).

## 7. Settings

- **English voice** and **Transcription:** *Automatic* picks what suits your computer's memory and shows what it picked. Choose one yourself to override it.
- **Run the models on:** leave it on the fastest available, unless speech sounds garbled.
