import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

from .font_files import FONT_DATA_DIRECTORY

PACKAGE_DIRECTORY = Path(__file__).parent
SCRIPTS = ("nicocomments-display-fps.lua", "nicocomments-url.lua")


def script_directory() -> Path:
    packaged = PACKAGE_DIRECTORY / "mpv"
    # The wheel adds the scripts, so a development install finds them at the repository root.
    return packaged if packaged.is_dir() else PACKAGE_DIRECTORY.parents[2]


def mpv_command(arguments: list[str], directory: Path, ytdl: str | None = None) -> list[str]:
    scripts = [f"--script={directory / name}" for name in SCRIPTS]
    # ytdl_hook looks in the mpv directories before PATH, so only its option makes the video and the comments
    # use one yt-dlp. The URL script follows this option, and a user option later in the arguments wins.
    ytdl_options = [f"--script-opts-append=ytdl_hook-ytdl_path={ytdl}"] if ytdl else []
    return ["mpv", *scripts, "--video-sync=display-resample", *ytdl_options, *arguments]


# The Lua script reads this variable only when the mpv configuration does not set fonts_dir.
def mpv_environment(environment: dict[str, str]) -> dict[str, str]:
    result = dict(environment)
    fonts = PACKAGE_DIRECTORY / FONT_DATA_DIRECTORY
    if fonts.is_dir() and not result.get("NICOCOMMENTS_FONTS_DIR"):
        result["NICOCOMMENTS_FONTS_DIR"] = str(fonts)
    return result


# The installer puts yt-dlp next to this command, which sysconfig does not know for --user installs.
# uv and pipx link the command from their tool environment, where the matching yt-dlp is.
def package_ytdl(command_path: str) -> str | None:
    command = os.path.abspath(shutil.which(command_path) or command_path)
    name = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
    # Not shutil.which, which on Windows also searches the current directory.
    for directory in dict.fromkeys((Path(os.path.realpath(command)).parent, Path(command).parent)):
        ytdl = directory / name
        if ytdl.is_file() and os.access(ytdl, os.X_OK) and runs_on_this_python(ytdl):
            return str(ytdl)
    return None


# A shared directory such as ~/.local/bin or a Homebrew prefix can hold a yt-dlp of another environment.
# pip and uv write the interpreter path into the scripts they install, in the shebang or in the Windows launcher.
# Another installer can name python3 in place of python in the same directory.
def runs_on_this_python(ytdl: Path) -> bool:
    try:
        # A launcher is small, unlike a standalone yt-dlp.exe.
        if os.name == "nt" and ytdl.stat().st_size > 1 << 20:
            return False
        with ytdl.open("rb") as file:
            data = file.read() if os.name == "nt" else file.read(1024)
    except OSError:
        return False
    interpreter = os.fsencode(os.path.join(os.path.dirname(sys.executable), "python"))
    if os.name == "nt":
        # uv keeps the path in a PE resource among binary data, and a path that starts with a drive is not part of
        # another path. Both uv and distlib write the .exe suffix.
        return re.search(re.escape(interpreter) + rb"[\w.]*?\.exe", data, re.IGNORECASE) is not None
    pattern = rb"(?<![\w.\-/])" + re.escape(interpreter) + rb"[\w.]*(?![\w.\-/])"
    return re.search(pattern, data) is not None


# cmd prefers the console wrapper mpv.com, but CreateProcess only adds .exe. Through a .bat or .cmd file, cmd would
# parse the arguments again, and a URL with & would run another command.
# A bare name for CreateProcess or a relative PATH entry would find an mpv in the current directory.
def windows_mpv(path: str) -> str | None:
    for directory in path.split(os.pathsep):
        directory = directory.strip('"')
        for name in ("mpv.com", "mpv.exe"):
            if os.path.isabs(directory) and os.path.isfile(os.path.join(directory, name)):
                return os.path.join(directory, name)
    return None


def main() -> int:
    arguments = sys.argv[1:]
    if not arguments:
        print("usage: nicocomments-play [mpv options] file|URL...", file=sys.stderr)
        return 2
    try:
        command = mpv_command(arguments, script_directory(), package_ytdl(sys.argv[0]))
        environment = mpv_environment(dict(os.environ))
        if os.name == "nt":
            # Ctrl+C reaches mpv too, which needs time to save the position and remove its files.
            signal.signal(signal.SIGINT, signal.SIG_IGN)
            # os.execvpe on Windows starts a new process and returns to the shell before mpv exits.
            mpv = windows_mpv(environment.get("PATH", ""))
            if mpv is None:
                raise FileNotFoundError
            command[0] = mpv
            return subprocess.run(command, env=environment).returncode
        os.execvpe(command[0], command, environment)
    except FileNotFoundError:
        print("nicocomments-play: mpv is not found", file=sys.stderr)
        return 127
    except OSError as e:
        print(f"nicocomments-play: cannot run mpv: {e}", file=sys.stderr)
        return 126
    except KeyboardInterrupt:
        return 130
