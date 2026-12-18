# AnkiMiner

![AnkiMiner: the player with the dictionary popup open](docs/screenshot.png)

AnkiMiner is a desktop app for learning Chinese by watching videos. It shows subtitles with each word colored by how well you already know it, opens a dictionary when you click a word, and creates Anki cards with the sentence, its audio and a picture from the video, all without leaving the player.

## Features

- Video player (mpv) for local files and YouTube links.
- Subtitles embedded in the video, external files (.srt, .ass, .ssa, .vtt) and YouTube subtitles.
- Sentences split into words, each colored by status: known, learning, unknown or ignored.
- Status read from Anki: a word is known when its card has an interval of at least 21 days (configurable).
- Dictionary popup with pinyin, CC-CEDICT and Yomitan-format dictionaries, including frequency lists.
- Anki cards through AnkiConnect with the sentence, the word, sentence audio, word audio and a screenshot.
- Optional AI explanation of a word in the context of its sentence, in the popup and in a card field, using free online models (Groq or Z.ai, with your own free API key).
- Subtitles shown in simplified Chinese, traditional Chinese or as in the original, with optional pinyin above them.
- Subtitle list and video statistics: percentage known, i+1 sentences and the most frequent unknown words.
- Library with the progress of each video.
- Statistics page: known words over time (rebuilt from your Anki review history), coverage of the most frequent words and of each HSK level with the words still missing, time and cards per day, which video to watch next, and the state of the cards you mined.

### Player shortcuts

| Key | Action |
|---|---|
| Space | pause and resume |
| A / D or arrow keys | previous and next subtitle |
| Q / W | select the previous and next word |
| 1, 2, 3, 4 | mark as known, learning, unknown and ignored |
| E | create a card |
| X | explain the word with AI |
| N | jump to the next sentence with a single unknown word |
| P | show or hide pinyin |
| G | show or hide the side panel |
| S | statistics |
| F | fullscreen |
| Esc | close the popup or leave fullscreen |

## Running

### Requirements

- Python 3.13 and [uv](https://docs.astral.sh/uv/).
- mpv (the `libmpv` library) and ffmpeg.
- A font with Chinese characters, such as Noto Sans CJK.
- Anki with the [AnkiConnect](https://ankiweb.net/shared/info/2055492159) add-on (code 2055492159), open while you use the app.

### Installation

```
git clone https://github.com/Bruno-Fernands/AnkiMiner.git
cd AnkiMiner
uv sync
uv run ankiminer
```

### First steps

1. Open Anki with AnkiConnect installed.
2. In Settings, on the Anki tab, choose the note types and fields that hold your words.
3. On the Cards tab, choose the note type and deck for new cards and what goes in each field.
4. On the Dictionaries tab, download CC-CEDICT or import a Yomitan dictionary (.zip).
5. Optional: on the AI tab, paste a free API key from [Groq](https://console.groq.com/keys) or [Z.ai](https://z.ai/manage-apikey/apikey-list) to get "Explain with AI" in the popup.
6. On the home screen, open a video or paste a YouTube link.
