# yt-dlp-nicocomments

A [yt-dlp](https://github.com/yt-dlp/yt-dlp) postprocessor plugin that converts
Niconico comments to an ASS subtitle track.

## Install

### uv

```sh
uv tool install yt-dlp --with-executables-from yt-dlp-nicocomments
```

### pip

```sh
pip install -U yt-dlp-nicocomments
```

### yt-dlp executable

Download the `.whl` file from the
[latest release](https://github.com/hiroki-io/yt-dlp-nicocomments/releases/latest)
and put it in a yt-dlp plugin directory:

| Platform     | Plugin directory            |
| ------------ | --------------------------- |
| macOS, Linux | `~/.config/yt-dlp/plugins/` |
| Windows      | `%APPDATA%\yt-dlp\plugins\` |

Then install [fontTools](https://github.com/fonttools/fonttools) (used for font
subsetting):

```sh
pipx install fonttools
```

## Usage

```sh
yt-dlp --embed-subs --use-postprocessor "NicoComments:when=video" \
  https://www.nicovideo.jp/watch/sm9
```

Separate options with semicolons after `NicoComments:`:

```sh
--use-postprocessor "NicoComments:when=video;lang=ja,en;nglevel=high"
```

### Alias

You can define an alias for the plugin in `~/.config/yt-dlp/config`:

```text
--alias --nico "--embed-subs --use-postprocessor NicoComments:when=video"
```

Then invoke the plugin with the alias:

```sh
yt-dlp --nico https://www.nicovideo.jp/watch/sm9
```

## Options

| Option         | Values                                   | Default  | Description                                       |
| -------------- | ---------------------------------------- | -------- | ------------------------------------------------- |
| `lang`         | `ja`, `en`, or `zh`, separated by commas | `ja`     | Comment languages                                 |
| `comments`     | A number of comments, or `all`           | `0`      | Minimum comments per language (`0` = recent only) |
| `nglevel`      | `high`, `medium`, `low`, or `none`       | `medium` | Hide comments many users NG'd (`high` hides most) |
| `opacity`      | A number from `0` to `1`                 | `1`      | Comment opacity                                   |
| `writejson`    | `true` or `false`                        | `false`  | Write comments to a JSON file                     |
| `defaulttrack` | `true` or `false`                        | `true`   | Mark the first comment track as default           |
| `embedfonts`   | `true` or `false`                        | `true`   | Attach the fonts with `--embed-subs`              |

## Examples

### Download the ASS file

```sh
yt-dlp --skip-download --write-subs --use-postprocessor "NicoComments:when=video" \
  https://www.nicovideo.jp/watch/sm9
```

The ASS file does not contain the fonts. Install the fonts listed in
[docs/fonts.md](https://github.com/hiroki-io/yt-dlp-nicocomments/blob/main/docs/fonts.md)
on the computer that plays it.

### Past comments

If the recent comments are fewer than `comments`, the plugin fetches past
comments until it has that many per language or none are left (`comments=all`
fetches all). Fetching past comments requires a free Niconico account:

```sh
yt-dlp --cookies-from-browser chrome --embed-subs \
  --use-postprocessor "NicoComments:when=video;comments=10000" \
  https://www.nicovideo.jp/watch/sm9
```

### Burn the comments into the video

With an FFmpeg build that includes libass:

```sh
ffmpeg -i video.mkv -vf subtitles=video.mkv -c:a copy video-burned.mp4
```

FFmpeg encodes the video again, so this takes time and lowers the quality.

## Play in mpv

`nicocomments-play` runs mpv with smooth scrolling comments, and can play a
Niconico URL without saving the video:

```sh
nicocomments-play video.mkv
nicocomments-play https://www.nicovideo.jp/watch/sm9
```

With the yt-dlp executable, use the launcher scripts in the repository instead
(see
[docs/mpv.md](https://github.com/hiroki-io/yt-dlp-nicocomments/blob/main/docs/mpv.md)).

## Fonts

The package includes Noto fonts under the SIL Open Font License 1.1. With
`--embed-subs`, the plugin saves the video as an MKV file and attaches the fonts
to it (unless `embedfonts=false`).

## Disclaimer

Niconico is a trademark or registered trademark of DWANGO Co., Ltd. This project
is not affiliated with or endorsed by DWANGO Co., Ltd.
