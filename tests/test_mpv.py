import functools
import http.server
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
URL_SCRIPT = TESTS.parent / "nicocomments-url.lua"
DISPLAY_FPS_SCRIPT = TESTS.parent / "nicocomments-display-fps.lua"
URL = "ytdl://https://www.nicovideo.jp/watch/sm9"
TIMEOUT = 30

# CI sets REQUIRE_MPV so that a missing mpv fails the tests instead of skipping them.
pytestmark = [
    pytest.mark.skipif(os.name == "nt", reason="the fake yt-dlp is a shell script"),
    pytest.mark.skipif(
        os.environ.get("REQUIRE_MPV") != "1" and not (shutil.which("mpv") and shutil.which("ffmpeg")),
        reason="mpv or ffmpeg is not installed",
    ),
]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    directory = tmp_path_factory.mktemp("media")
    source = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=64x36:d=0.5"]
    subprocess.run([*source, "-c:v", "mpeg4", directory / "video.mkv"], check=True)
    subprocess.run([*source, "-frames:v", "1", directory / "image.png"], check=True)
    return directory


@pytest.fixture(scope="module")
def video_url(media):
    # ytdl_hook rejects file URLs.
    handler = functools.partial(QuietHandler, directory=str(media))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/video.mkv"
        server.shutdown()


def read_json_lines(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


class Mpv:
    def __init__(self, directory, video_url):
        self.home = directory / "home"
        self.home.mkdir()
        self.ytdl = directory / "yt-dlp"
        self.ytdl.write_text(f'#!/bin/sh\nexec {shlex.join([sys.executable, str(TESTS / "fake_ytdl.py")])} "$@"\n')
        self.ytdl.chmod(0o755)
        self.calls_path = directory / "calls"
        self.probe_path = directory / "probe"
        self.ready_path = directory / "ready"
        inherited = {
            name: value for name, value in os.environ.items() if not name.startswith(("NICOCOMMENTS_", "XDG_", "MPV_"))
        }
        self.environment = {
            **inherited,
            "HOME": str(self.home),
            "no_proxy": "*",
            "PROBE_OUTPUT": str(self.probe_path),
            "FAKE_YTDL_CALLS": str(self.calls_path),
            "FAKE_YTDL_READY": str(self.ready_path),
            "FAKE_YTDL_VIDEO": video_url,
        }

    def start(self, *arguments, scripts=(URL_SCRIPT,), **environment):
        command = ["mpv", "--no-config", "--vo=null", "--ao=null", f"--script-opts=ytdl_hook-ytdl_path={self.ytdl}"]
        command += [f"--script={script}" for script in (*scripts, TESTS / "mpv_probe.lua")]
        return subprocess.Popen(
            [*command, *arguments],
            env={**self.environment, **environment},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
        )

    def run(self, *arguments, **options):
        with self.start(*arguments, **options) as process:
            try:
                output, _ = process.communicate(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
        assert process.returncode == 0, output
        return output

    @property
    def states(self):
        return read_json_lines(self.probe_path)

    @property
    def comment_calls(self):
        return [call for call in read_json_lines(self.calls_path) if "--skip-download" in call]

    @property
    def files(self):
        return [path for path in self.home.rglob("*") if path.is_file()]


@pytest.fixture
def mpv(tmp_path, video_url):
    return Mpv(tmp_path, video_url)


def subtitles(*languages, selected=None):
    return [{"lang": language, "selected": language == selected} for language in languages]


def test_comments_are_loaded_and_the_files_are_removed(mpv):
    mpv.run(URL)
    [state] = mpv.states
    assert state["subtitles"] == subtitles("en", "ja", selected="en")
    [call] = mpv.comment_calls
    assert call[-4:] == ["--use-postprocessor", "NicoComments:when=video", "--", "https://www.nicovideo.jp/watch/sm9"]
    assert Path(call[call.index("--output") + 1]).is_relative_to(mpv.home)
    assert mpv.files == []


def test_video_waits_for_slow_comments(mpv):
    mpv.run(URL, FAKE_YTDL_MODE="slow")
    assert mpv.states[0]["subtitles"] == subtitles("en", "ja", selected="en")
    assert mpv.files == []


def test_tracks_follow_the_order_of_the_lang_option(mpv):
    mpv.run(URL, NICOCOMMENTS_OPTIONS="lang=ja,en")
    assert mpv.states[0]["subtitles"] == subtitles("ja", "en", selected="ja")
    assert "NicoComments:when=video;lang=ja,en" in mpv.comment_calls[0]


def test_no_track_is_selected_with_the_defaulttrack_option_off(mpv):
    mpv.run(URL, NICOCOMMENTS_OPTIONS="defaulttrack=false")
    assert mpv.states[0]["subtitles"] == subtitles("en", "ja")


def test_fonts_directory_is_set_only_for_niconico_videos(mpv, media):
    mpv.run(URL, str(media / "video.mkv"), NICOCOMMENTS_FONTS_DIR="/fonts")
    assert [state.get("fonts_dir") == "/fonts" for state in mpv.states] == [True, False]


def test_video_plays_with_a_warning_when_the_comments_fail(mpv):
    output = mpv.run(URL, FAKE_YTDL_MODE="fail")
    assert "ERROR: the comments failed" in output
    assert "Cannot load the comments" in output
    [state] = mpv.states
    assert "subtitles" not in state


def test_each_playlist_entry_loads_its_own_comments(mpv):
    mpv.run(URL, URL)
    assert [state["subtitles"] for state in mpv.states] == [subtitles("en", "ja", selected="en")] * 2
    first, second = (call[call.index("--output") + 1] for call in mpv.comment_calls)
    assert first != second
    assert mpv.files == []


def test_comments_are_loaded_once_when_the_script_is_loaded_twice(mpv):
    mpv.run(URL, scripts=(URL_SCRIPT, URL_SCRIPT))
    assert len(mpv.comment_calls) == 1
    assert mpv.states[0]["subtitles"] == subtitles("en", "ja", selected="en")


@pytest.mark.parametrize(
    ("url", "loads"),
    [
        ("https://nico.ms/sm9", True),
        ("https://sp.nicovideo.jp/watch/1173108780", True),
        ("https://www.nicovideo.jp/shorts/so38016254", True),
        ("https://nico.ms/lv1", False),
        ("https://www.nicovideo.jp/user/1", False),
        ("https://example.com/watch/sm9", False),
    ],
)
def test_comments_are_loaded_only_for_niconico_video_urls(mpv, url, loads):
    mpv.run(f"ytdl://{url}")
    assert len(mpv.states) == 1
    assert [call[-1] for call in mpv.comment_calls] == ([url] if loads else [])


def test_raw_options_are_passed_before_the_options_of_the_script(mpv):
    mpv.run("--ytdl-raw-options=cookies=/cookies.txt,no-mtime=,proxy=", "--ytdl-format=best", URL)
    [call] = mpv.comment_calls
    for option, value in [("--cookies", "/cookies.txt"), ("--proxy", ""), ("--format", "best")]:
        assert call[call.index(option) + 1] == value
        assert call.index(option) < call.index("--no-simulate")
    assert call[call.index("--no-mtime") + 1].startswith("--")


def test_files_are_removed_when_mpv_quits_while_the_comments_load(mpv):
    with mpv.start(URL, FAKE_YTDL_MODE="hang") as process:
        try:
            deadline = time.monotonic() + TIMEOUT
            while not mpv.ready_path.exists() and process.poll() is None and time.monotonic() < deadline:
                # The sleeps fixture replaces time.sleep.
                threading.Event().wait(0.05)
            assert mpv.ready_path.exists()
            assert len(mpv.files) == 2
            process.send_signal(signal.SIGTERM)
            process.communicate(timeout=TIMEOUT)
        finally:
            process.kill()
    assert mpv.files == []


def test_only_stale_files_of_the_script_are_removed(mpv):
    mpv.run(URL)
    directory = Path(mpv.comment_calls[0][mpv.comment_calls[0].index("--output") + 1]).parent
    stale, recent, other = (directory / name for name in ("1-a-1.sm9.ass", "1-b-1.sm9.ass", "other.ass"))
    for path in (stale, recent, other):
        path.touch()
    for path in (stale, other):
        os.utime(path, (0, 0))
    mpv.run(URL)
    assert sorted(mpv.files) == sorted([recent, other])


def test_display_fps_filter_is_not_used_for_images(mpv, media):
    video, image = str(media / "video.mkv"), str(media / "image.png")
    # mpv reports the display FPS after it loads the first file.
    arguments = ["--display-fps-override=50", "--image-display-duration=0.1", video, image, video]
    mpv.run(*arguments, scripts=(DISPLAY_FPS_SCRIPT,))
    assert [state["vf"] for state in mpv.states[1:]] == ["", "@display-fps:fps=fps=50"]
