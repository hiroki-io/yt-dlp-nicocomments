import os
import sys
from pathlib import Path

import pytest

from yt_dlp_plugins.postprocessor._nicocomments import play


def test_mpv_command_loads_the_scripts():
    directory = Path("scripts")
    assert play.mpv_command(["--fs", "video.mkv"], directory) == [
        "mpv",
        f"--script={directory / 'nicocomments-display-fps.lua'}",
        f"--script={directory / 'nicocomments-url.lua'}",
        "--video-sync=display-resample",
        "--fs",
        "video.mkv",
    ]


def test_mpv_command_sets_the_yt_dlp_of_mpv():
    command = play.mpv_command(["video.mkv"], Path("scripts"), "/venv/bin/yt-dlp")
    assert command[-2:] == ["--script-opts-append=ytdl_hook-ytdl_path=/venv/bin/yt-dlp", "video.mkv"]


def test_script_directory_of_the_wheel(monkeypatch, tmp_path):
    package = tmp_path / "yt_dlp_plugins" / "postprocessor" / "_nicocomments"
    (package / "mpv").mkdir(parents=True)
    monkeypatch.setattr(play, "PACKAGE_DIRECTORY", package)
    assert play.script_directory() == package / "mpv"


@pytest.mark.skipif((play.PACKAGE_DIRECTORY / "mpv").is_dir(), reason="runs from the installed wheel")
def test_script_directory_of_a_clone():
    assert play.script_directory() == Path(play.__file__).parents[3]
    assert all((play.script_directory() / name).is_file() for name in play.SCRIPTS)


YTDL = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"


def make_ytdl(directory, python=sys.executable):
    ytdl = directory / YTDL
    ytdl.write_text(f"#!{python}\n")
    ytdl.chmod(0o755)
    return ytdl


def test_mpv_environment_sets_the_fonts(monkeypatch, tmp_path):
    (tmp_path / "font_data").mkdir()
    monkeypatch.setattr(play, "PACKAGE_DIRECTORY", tmp_path)
    assert play.mpv_environment({"PATH": "/usr/bin"}) == {
        "PATH": "/usr/bin",
        "NICOCOMMENTS_FONTS_DIR": str(tmp_path / "font_data"),
    }


def test_package_ytdl_uses_the_yt_dlp_next_to_the_command(tmp_path):
    ytdl = make_ytdl(tmp_path.resolve())
    assert play.package_ytdl(str(tmp_path / "nicocomments-play")) == str(ytdl)


def test_package_ytdl_skips_a_yt_dlp_of_another_python(tmp_path):
    make_ytdl(tmp_path, "/other/bin/python")
    assert play.package_ytdl(str(tmp_path / "nicocomments-play")) is None


@pytest.mark.skipif(os.name == "nt", reason="Windows launchers are binary")
@pytest.mark.parametrize(
    ("shebang", "expected"),
    [
        ("#!{bin}python3\n", True),
        ("#!/bin/sh\n'''exec' '{bin}python' \"$0\" \"$@\"\n' '''\n", True),
        ("#!/other{bin}python\n", False),
        ("#!{bin}python-tools/python\n", False),
    ],
)
def test_runs_on_this_python(tmp_path, shebang, expected):
    ytdl = tmp_path / "yt-dlp"
    ytdl.write_text(shebang.format(bin=os.path.join(os.path.dirname(sys.executable), "")))
    assert play.runs_on_this_python(ytdl) is expected


@pytest.mark.skipif(os.name != "nt", reason="Windows launchers are binary")
def test_runs_on_this_python_with_a_windows_launcher(tmp_path):
    launcher = tmp_path / "yt-dlp.exe"
    launcher.write_bytes(b"MZ\x90\x00" + os.fsencode(sys.executable.upper()) + b"/\x00\x00UVSC")
    assert play.runs_on_this_python(launcher)
    other = os.path.join(os.path.dirname(sys.executable), "python-tools", "Scripts", "yt-dlp.cmd")
    launcher.write_bytes(b"MZ\x90\x00" + os.fsencode(other) + b"\x00")
    assert not play.runs_on_this_python(launcher)
    launcher.write_bytes(os.fsencode(sys.executable) + bytes(1 << 20))
    assert not play.runs_on_this_python(launcher)


@pytest.mark.skipif(os.name == "nt", reason="needs symlinks")
def test_package_ytdl_follows_the_command_link(tmp_path):
    tool = tmp_path / "tool" / "bin"
    tool.mkdir(parents=True)
    links = tmp_path / "bin"
    links.mkdir()
    make_ytdl(links)
    ytdl = make_ytdl(tool)
    (tool / "nicocomments-play").touch()
    (links / "nicocomments-play").symlink_to(tool / "nicocomments-play")
    assert play.package_ytdl(str(links / "nicocomments-play")) == str(ytdl.resolve())


@pytest.mark.skipif(os.name == "nt", reason="needs symlinks")
def test_package_ytdl_falls_back_to_the_command_directory(tmp_path):
    tool = tmp_path / "tool"
    tool.mkdir()
    links = tmp_path / "bin"
    links.mkdir()
    ytdl = make_ytdl(links)
    command = links / "nicocomments-play"
    command.symlink_to(tool / "nicocomments-play")
    assert play.package_ytdl(str(command)) == str(ytdl)


def test_package_ytdl_ignores_the_current_directory(monkeypatch, tmp_path):
    bin_directory = tmp_path / "bin"
    bin_directory.mkdir()
    make_ytdl(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert play.package_ytdl(str(bin_directory / "nicocomments-play")) is None


def test_mpv_environment_keeps_the_user_value(monkeypatch, tmp_path):
    (tmp_path / "font_data").mkdir()
    monkeypatch.setattr(play, "PACKAGE_DIRECTORY", tmp_path)
    assert play.mpv_environment({"NICOCOMMENTS_FONTS_DIR": "/fonts"}) == {"NICOCOMMENTS_FONTS_DIR": "/fonts"}


def test_mpv_environment_replaces_an_empty_value(monkeypatch, tmp_path):
    (tmp_path / "font_data").mkdir()
    monkeypatch.setattr(play, "PACKAGE_DIRECTORY", tmp_path)
    assert play.mpv_environment({"NICOCOMMENTS_FONTS_DIR": ""}) == {
        "NICOCOMMENTS_FONTS_DIR": str(tmp_path / "font_data")
    }


def test_mpv_environment_skips_missing_fonts(monkeypatch, tmp_path):
    monkeypatch.setattr(play, "PACKAGE_DIRECTORY", tmp_path)
    assert play.mpv_environment({}) == {}


def test_main_without_arguments(monkeypatch, capsys):
    monkeypatch.setattr(play.sys, "argv", ["nicocomments-play"])
    assert play.main() == 2
    assert "usage" in capsys.readouterr().err


def test_main_runs_mpv(monkeypatch):
    calls = []
    monkeypatch.setattr(play.sys, "argv", ["nicocomments-play", "video.mkv"])
    monkeypatch.setattr(play.signal, "signal", lambda signal_number, handler: None)
    monkeypatch.setattr(play, "windows_mpv", lambda path: "mpv")
    if os.name == "nt":
        monkeypatch.setattr(play.subprocess, "run", lambda command, env: calls.append(command) or Ok())
    else:
        monkeypatch.setattr(play.os, "execvpe", lambda file, command, env: calls.append(command))
    play.main()
    assert calls == [play.mpv_command(["video.mkv"], play.script_directory(), play.package_ytdl("nicocomments-play"))]


def make_directories(tmp_path, contents):
    directories = []
    for index, names in enumerate(contents):
        directory = tmp_path / str(index)
        directory.mkdir()
        for name in names:
            (directory / name).touch()
        directories.append(str(directory))
    return directories


def test_windows_mpv_takes_the_first_directory(tmp_path):
    directories = make_directories(tmp_path, [["mpv.exe"], ["mpv.com", "mpv.exe"]])
    assert play.windows_mpv(os.pathsep.join(directories)) == os.path.join(directories[0], "mpv.exe")


def test_windows_mpv_prefers_the_console_wrapper(tmp_path):
    directories = make_directories(tmp_path, [["mpv.exe", "mpv.com"]])
    assert play.windows_mpv(os.pathsep.join(directories)) == os.path.join(directories[0], "mpv.com")


def test_windows_mpv_skips_batch_files_and_the_current_directory(monkeypatch, tmp_path):
    directories = make_directories(tmp_path, [["mpv.cmd", "mpv.bat"], ["mpv.exe"]])
    monkeypatch.chdir(directories[1])
    assert play.windows_mpv(os.pathsep.join([directories[0], "."])) is None


def test_main_without_mpv(monkeypatch, capsys):
    fail(monkeypatch, FileNotFoundError())
    assert play.main() == 127
    assert "mpv is not found" in capsys.readouterr().err


@pytest.mark.skipif(os.name != "nt", reason="windows_mpv is only used on Windows")
def test_main_without_mpv_on_path(monkeypatch, capsys):
    monkeypatch.setattr(play.sys, "argv", ["nicocomments-play", "video.mkv"])
    monkeypatch.setattr(play.signal, "signal", lambda signal_number, handler: None)
    monkeypatch.setattr(play, "windows_mpv", lambda path: None)
    assert play.main() == 127
    assert "mpv is not found" in capsys.readouterr().err


def test_main_with_an_mpv_that_cannot_run(monkeypatch, capsys):
    fail(monkeypatch, PermissionError("Permission denied"))
    assert play.main() == 126
    assert "cannot run mpv: Permission denied" in capsys.readouterr().err


def fail(monkeypatch, error):
    def run(*args, **kwargs):
        raise error

    monkeypatch.setattr(play.sys, "argv", ["nicocomments-play", "video.mkv"])
    monkeypatch.setattr(play.signal, "signal", lambda signal_number, handler: None)
    monkeypatch.setattr(play, "windows_mpv", lambda path: "mpv")
    monkeypatch.setattr(play.subprocess, "run", run)
    monkeypatch.setattr(play.os, "execvpe", run)


class Ok:
    returncode = 0
