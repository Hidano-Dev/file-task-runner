import shutil
import sys

import pytest

from conftest import python_cmd, toml_str, write
from file_task_runner import cli
from file_task_runner.config import builtin_tasks_dir

COPY = "import sys, shutil; shutil.copy(sys.argv[1], sys.argv[2])"
FAIL_ON_B = "import sys; sys.exit(1 if sys.argv[1].endswith('b.txt') else 0)"


def run(*args: str) -> int:
    return cli.main([*args, "--no-pause", "--delete-source", "no", "--rename-meta", "no"])


def add_task(home, body: str) -> None:
    write(home / "tasks" / "test.toml", body)


def test_runs_each_file_and_writes_outputs(home, tmp_path, capsys):
    add_task(home, f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/out/{{stem}}.bak"\next = [".txt"]\n')
    write(tmp_path / "in" / "a.txt", "A")
    write(tmp_path / "in" / "sub" / "b.txt", "B")
    write(tmp_path / "in" / "c.png")
    assert run("copy", str(tmp_path / "in")) == 0
    assert (tmp_path / "in" / "out" / "a.bak").read_text() == "A"
    assert (tmp_path / "in" / "sub" / "out" / "b.bak").read_text() == "B"
    assert "ignored by ext 1" in capsys.readouterr().out


def test_failures_are_listed_and_exit_code_is_1(home, tmp_path, capsys):
    add_task(home, f'[t]\ncmd = [{toml_str(sys.executable)}, "-c", "{FAIL_ON_B}", "{{path}}"]\n')
    write(tmp_path / "a.txt")
    write(tmp_path / "b.txt")
    assert run("t", str(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "failed 1" in out and "b.txt  (exit code 1)" in out


def test_missing_required_command_stops_before_running(home, tmp_path, capsys):
    add_task(home, f'[t]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}.bak"\n'
                   'requires = ["ffmpeg", "no-such-command-xyz"]\n')
    write(tmp_path / "a.txt")
    assert run("t", str(tmp_path / "a.txt")) == 2
    assert not (tmp_path / "a.bak").exists()
    err = capsys.readouterr().err
    assert "no-such-command-xyz" in err
    assert ("ffmpeg" in err.split("\n")[0]) == (shutil.which("ffmpeg") is None)


def test_stdout_is_saved_to_file(home, tmp_path):
    add_task(home, f'[t]\ncmd = [{toml_str(sys.executable)}, "-c", "print(42)"]\nstdout = "{{dir}}/{{stem}}.out"\n')
    write(tmp_path / "a.txt")
    assert run("t", str(tmp_path / "a.txt")) == 0
    assert (tmp_path / "a.out").read_text().strip() == "42"


def test_failed_command_removes_partial_stdout_file(home, tmp_path):
    add_task(home, f'[t]\ncmd = [{toml_str(sys.executable)}, "-c", "print(1); raise SystemExit(3)"]\nstdout = "{{dir}}/{{stem}}.out"\n')
    write(tmp_path / "a.txt")
    assert run("t", str(tmp_path / "a.txt")) == 1
    assert not (tmp_path / "a.out").exists()


@pytest.mark.parametrize("on_exists, expected_old, expected_new", [
    ("overwrite", "NEW", None),
    ("skip", "OLD", None),
    ("rename", "OLD", "NEW"),
])
def test_on_exists(home, tmp_path, on_exists, expected_old, expected_new):
    add_task(home, f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}.bak"\n')
    write(tmp_path / "a.txt", "NEW")
    write(tmp_path / "a.bak", "OLD")
    assert run("copy", str(tmp_path / "a.txt"), "--on-exists", on_exists) == 0
    assert (tmp_path / "a.bak").read_text() == expected_old
    renamed = tmp_path / "a (1).bak"
    assert (renamed.read_text() if renamed.exists() else None) == expected_new


def test_cancel_runs_nothing(home, tmp_path):
    add_task(home, f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}.bak"\n')
    write(tmp_path / "a.txt", "NEW")
    write(tmp_path / "b.txt", "NEW")
    write(tmp_path / "a.bak", "OLD")
    assert run("copy", str(tmp_path / "a.txt"), str(tmp_path / "b.txt"), "--on-exists", "cancel") == 1
    assert (tmp_path / "a.bak").read_text() == "OLD"
    assert not (tmp_path / "b.bak").exists()


def test_unknown_task_and_command_not_found(home, tmp_path, capsys):
    add_task(home, '[t]\ncmd = ["definitely-not-a-command-ftr"]\n')
    write(tmp_path / "a.txt")
    assert run("nope", str(tmp_path)) == 2
    assert run("t", str(tmp_path)) == 1
    assert "command not found" in capsys.readouterr().out


def test_os_restricted_task(home, tmp_path, monkeypatch):
    add_task(home, '[t]\ncmd = ["x"]\nos = ["macos"]\n')
    monkeypatch.setattr(cli, "current_os", lambda: "windows")
    assert run("t", str(tmp_path)) == 2


def test_missing_path_is_an_error(home, tmp_path):
    add_task(home, f'[t]\ncmd = [{toml_str(sys.executable)}, "-c", ""]\n')
    assert run("t", str(tmp_path / "missing.txt")) == 1


def test_pause_modes(home, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.executor, "wait_for_enter", lambda: calls.append(1))
    add_task(home, f'[ok]\ncmd = [{toml_str(sys.executable)}, "-c", ""]\npause = "on_error"\n'
                   f'[always]\ncmd = [{toml_str(sys.executable)}, "-c", ""]\n')
    write(tmp_path / "a.txt")
    cli.main(["ok", str(tmp_path)])
    assert calls == []
    cli.main(["always", str(tmp_path)])
    assert calls == [1]


def test_list(home, capsys):
    assert cli.main(["list"]) == 0
    assert "convert_mp4" in capsys.readouterr().out


def test_builtin_sha256(home, tmp_path):
    import hashlib

    src = write(tmp_path / "日本語.bin", "data")
    assert run("sha256", str(src)) == 0
    expected = f"{hashlib.sha256(b'data').hexdigest()} *日本語.bin\n"
    assert (tmp_path / "日本語.sha256").read_text(encoding="utf-8") == expected


def test_script_task_runs_builtin_docx2md(home, tmp_path):
    import zipfile

    docx = tmp_path / "a.docx"
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    xml = (f'<w:document {w}><w:body>'
           '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Title</w:t></w:r></w:p>'
           '<w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>item</w:t></w:r><w:r><w:t> 一</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>body</w:t></w:r></w:p>'
           '</w:body></w:document>')
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", xml)
    assert run("docx2md", str(docx)) == 0
    assert (tmp_path / "a.md").read_text(encoding="utf-8") == "# Title\n- item 一\nbody\n"

@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_builtin_convert_flac_downsamples_and_moves_unity_meta(home, tmp_path):
    import subprocess

    src = tmp_path / "日本語 96k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.2:r=96000",
                    "-c:a", "pcm_s24le", str(src)], check=True)
    write(tmp_path / "日本語 96k.wav.meta", "guid: x\n")
    assert cli.main(["convert_flac", str(tmp_path), "--no-pause",
                     "--rename-meta", "yes", "--delete-source", "no"]) == 0
    out = tmp_path / "日本語 96k.flac"
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,sample_fmt",
                           "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert info.stdout.strip() == "s16,48000"
    assert (tmp_path / "日本語 96k.flac.meta").read_text(encoding="utf-8") == "guid: x\n"
    assert not (tmp_path / "日本語 96k.wav.meta").exists()
    assert src.exists()


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_builtin_convert_hap_pads_to_multiple_of_4_and_copies_audio(home, tmp_path):
    import subprocess

    encoders = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if " hap " not in encoders:
        pytest.skip("ffmpeg has no HAP encoder")
    src = tmp_path / "clip.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=66x34:d=0.2:r=30",
                    "-f", "lavfi", "-i", "sine=d=0.2", "-c:v", "mjpeg", "-c:a", "pcm_s16le",
                    "-shortest", str(src)], check=True)
    assert run("convert_hap", str(src)) == 0
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
                           "-of", "csv=p=0", str(tmp_path / "clip_hap.mov")],
                          capture_output=True, text=True, check=True)
    assert info.stdout.split() == ["hap,68,36", "pcm_s16le"]


def test_convert_flac_target_rate():
    sys.path.insert(0, str(builtin_tasks_dir()))
    from convert_flac import target_rate

    assert [target_rate(r) for r in (22050, 44100, 48000, 88200, 96000, 176400, 192000)] == [
        22050, 44100, 48000, 44100, 48000, 44100, 48000]

@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_split_then_convert_flac_is_bit_exact_for_16bit_source(home, tmp_path):
    import subprocess

    def md5(*args: str) -> str:
        return subprocess.run(["ffmpeg", "-v", "error", *args, "-f", "md5", "-"],
                              capture_output=True, text=True, check=True).stdout.strip()

    src = tmp_path / "st.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=0.2:r=48000",
                    "-f", "lavfi", "-i", "sine=f=1000:d=0.2:r=48000", "-filter_complex", "amerge",
                    "-c:a", "pcm_s16le", str(src)], check=True)
    assert run("split_channels", str(src)) == 0
    assert run("convert_flac", str(tmp_path / "st_left.wav")) == 0
    assert md5("-i", str(tmp_path / "st_left.flac")) == md5("-i", str(src), "-af", "pan=mono|c0=c0")

def test_script_exit_code_3_counts_as_skipped(home, tmp_path, capsys):
    write(home / "tasks" / "skip_b.py", "import sys\nsys.exit(3 if sys.argv[1].endswith('b.txt') else 0)\n")
    add_task(home, '[t]\nscript = "skip_b.py"\noutput = "{dir}/{stem}.out"\n')
    write(tmp_path / "in" / "a.txt")
    write(tmp_path / "in" / "b.txt")
    assert run("t", str(tmp_path / "in")) == 0
    out = capsys.readouterr().out
    assert "ok 1" in out and "skipped 1" in out


@pytest.mark.parametrize(("answer", "deleted"), [("y", True), ("s", False)])
def test_delete_source_ask(home, tmp_path, monkeypatch, answer, deleted):
    add_task(home, f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}.bak"\n'
                   'ext = [".txt"]\ndelete_source = "ask"\n')
    src = write(tmp_path / "a.txt", "A")
    monkeypatch.setattr("builtins.input", lambda _: answer)
    assert cli.main(["copy", str(src), "--no-pause"]) == 0
    assert (tmp_path / "a.bak").read_text() == "A"
    assert src.exists() is not deleted


def test_delete_source_keeps_failed_inputs(home, tmp_path):
    add_task(home, f'[t]\ncmd = {python_cmd(FAIL_ON_B)}\noutput = "{{dir}}/{{stem}}.out"\n'
                   'delete_source = "ask"\n')
    a, b = write(tmp_path / "a.txt"), write(tmp_path / "b.txt")
    # The command writes no output, so even the succeeded job keeps its input.
    cli.main(["t", str(tmp_path), "--no-pause", "--delete-source", "yes"])
    assert a.exists() and b.exists()


def test_delete_source_never_deletes_inputs_of_tasks_without_output(home, tmp_path):
    add_task(home, f'[t]\ncmd = [{toml_str(sys.executable)}, "-c", ""]\n')
    src = write(tmp_path / "a.txt")
    assert cli.main(["t", str(src), "--no-pause", "--delete-source", "yes"]) == 0
    assert src.exists()


META_TASK = (f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}.bak"\next = [".txt"]\n'
             'rename_meta = "ask"\ndelete_source = "ask"\n')


@pytest.mark.parametrize(("answer", "renamed"), [("y", True), ("s", False)])
def test_rename_meta_ask(home, tmp_path, monkeypatch, answer, renamed):
    add_task(home, META_TASK)
    src = write(tmp_path / "a.txt", "A")
    write(tmp_path / "a.txt.meta", "guid: x\n")
    answers = iter([answer, "s"])  # rename prompt, then delete prompt
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert cli.main(["copy", str(src), "--no-pause"]) == 0
    assert (tmp_path / "a.bak.meta").exists() is renamed
    assert (tmp_path / "a.txt.meta").exists() is not renamed
    assert src.exists()


def test_rename_meta_keeps_existing_output_meta(home, tmp_path, capsys):
    add_task(home, META_TASK)
    src = write(tmp_path / "a.txt", "A")
    write(tmp_path / "a.txt.meta", "guid: old\n")
    write(tmp_path / "a.bak.meta", "guid: new\n")
    cli.main(["copy", str(src), "--no-pause", "--rename-meta", "yes", "--delete-source", "no"])
    assert (tmp_path / "a.bak.meta").read_text() == "guid: new\n"
    assert (tmp_path / "a.txt.meta").exists()
    assert "a.txt.meta is not renamed" in capsys.readouterr().out


def test_delete_source_also_deletes_leftover_meta(home, tmp_path):
    add_task(home, META_TASK)
    src = write(tmp_path / "a.txt", "A")
    write(tmp_path / "a.txt.meta", "guid: x\n")
    cli.main(["copy", str(src), "--no-pause", "--rename-meta", "no", "--delete-source", "yes"])
    assert not src.exists() and not (tmp_path / "a.txt.meta").exists()
    assert (tmp_path / "a.bak").exists()


SPLIT = "import sys, shutil; [shutil.copy(sys.argv[1], o) for o in sys.argv[2:]]"
SPLIT_TASK = (f"[split]\ncmd = [{toml_str(sys.executable)}, '-c', {toml_str(SPLIT)}, '{{path}}', "
              "'{output[0]}', '{output[1]}']\n"
              'output = ["{dir}/{stem}_left.bak", "{dir}/{stem}_right.bak"]\n'
              'rename_meta = "ask"\n')


@pytest.mark.parametrize(("answers", "moved_to"), [
    (["y"], "a_left.bak.meta"),
    (["s", "y"], "a_right.bak.meta"),
    (["s", "s"], None),
])
def test_rename_meta_offers_each_output_in_order(home, tmp_path, monkeypatch, answers, moved_to):
    add_task(home, SPLIT_TASK)
    src = write(tmp_path / "a.txt", "A")
    write(tmp_path / "a.txt.meta", "guid: x\n")
    it = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(it))
    assert cli.main(["split", str(src), "--no-pause"]) == 0
    assert list(it) == []  # every answer was asked for, no more
    metas = {p.name for p in tmp_path.glob("*.meta")}
    assert metas == {moved_to or "a.txt.meta"}


def test_rename_meta_falls_back_to_next_output_when_first_has_meta(home, tmp_path, monkeypatch, capsys):
    add_task(home, SPLIT_TASK)
    src = write(tmp_path / "a.txt", "A")
    write(tmp_path / "a.txt.meta", "guid: x\n")
    write(tmp_path / "a_left.bak.meta", "guid: left\n")
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert cli.main(["split", str(src), "--no-pause"]) == 0
    assert (tmp_path / "a_right.bak.meta").read_text() == "guid: x\n"
    assert (tmp_path / "a_left.bak.meta").read_text() == "guid: left\n"
    assert "not renamed" not in capsys.readouterr().out


PARAM_TASK = (f'[copy]\ncmd = {python_cmd(COPY)}\noutput = "{{dir}}/{{stem}}_{{size}}.bak"\n'
              'ext = [".txt"]\n'
              "[copy.params.size]\nprompt = 'Size'\ndefault = '8'\npattern = '[0-9]+'\n")


def test_param_is_asked_once_and_used_in_output(home, tmp_path, monkeypatch, capsys):
    add_task(home, PARAM_TASK)
    write(tmp_path / "a.txt", "A")
    write(tmp_path / "b.txt", "B")
    answers = iter(["abc", "32"])  # invalid first, then valid
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert run("copy", str(tmp_path)) == 0
    assert (tmp_path / "a_32.bak").read_text() == "A"
    assert (tmp_path / "b_32.bak").read_text() == "B"
    assert "invalid value: 'abc'" in capsys.readouterr().out


def test_param_default_and_cli_value(home, tmp_path, monkeypatch):
    add_task(home, PARAM_TASK)
    src = write(tmp_path / "a.txt", "A")
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert run("copy", str(src)) == 0
    assert (tmp_path / "a_8.bak").exists()
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("must not ask"))
    assert run("copy", str(src), "--param", "size=5") == 0
    assert (tmp_path / "a_5.bak").exists()
    assert run("copy", str(src), "--param", "size=x") == 2
    assert run("copy", str(src), "--param", "nope=1") == 2


def test_param_prompt_cancel_runs_nothing(home, tmp_path, monkeypatch):
    add_task(home, PARAM_TASK)
    src = write(tmp_path / "a.txt", "A")

    def eof(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert run("copy", str(src)) == 1
    assert list(tmp_path.glob("*.bak")) == []


def test_param_is_passed_to_scripts_as_env(home, tmp_path):
    write(home / "tasks" / "env.py",
          "import os, sys, pathlib\npathlib.Path(sys.argv[2]).write_text(os.environ['RUNNER_PARAM_SIZE'])\n")
    add_task(home, '[t]\nscript = "env.py"\noutput = "{dir}/{stem}.out"\n'
                   "[t.params.size]\nprompt = 'Size'\n")
    src = write(tmp_path / "a.txt")
    assert run("t", str(src), "--param", "size=640x480") == 0
    assert (tmp_path / "a.out").read_text() == "640x480"


def test_image_resize_scale_arg():
    sys.path.insert(0, str(builtin_tasks_dir()))
    from image_resize import scale_arg

    assert scale_arg("1024") == "1024:1024"
    assert scale_arg("1920X1080") == "1920:1080"


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_builtin_image_resize_writes_next_to_input_and_moves_meta(home, tmp_path):
    import subprocess

    src = tmp_path / "img.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x32",
                    "-frames:v", "1", str(src)], check=True)
    write(tmp_path / "img.png.meta", "guid: x\n")
    assert cli.main(["image_resize", str(src), "--param", "size=16x8", "--no-pause",
                     "--rename-meta", "yes", "--delete-source", "yes"]) == 0
    out = tmp_path / "img_16x8.png"
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert info.stdout.strip() == "16,8"
    assert (tmp_path / "img_16x8.png.meta").read_text(encoding="utf-8") == "guid: x\n"
    assert not src.exists() and not (tmp_path / "img.png.meta").exists()


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
def test_split_channels_keeps_24bit_and_skips_mono(home, tmp_path, capsys):
    import subprocess

    st = tmp_path / "st.flac"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=0.2:r=48000",
                    "-af", "aformat=sample_fmts=dbl,volume=0.3", "-ac", "2", "-sample_fmt", "s32",
                    "-c:a", "flac", str(st)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=0.2",
                    str(tmp_path / "mono.wav")], check=True)
    write(tmp_path / "note.txt")
    assert run("split_channels", str(tmp_path)) == 0
    fmt = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,channels",
                          "-of", "csv=p=0", str(tmp_path / "st_left.wav")],
                         capture_output=True, text=True, check=True).stdout.strip()
    assert fmt == "pcm_s24le,1"
    assert not (tmp_path / "mono_left.wav").exists()
    assert "skipped 2" in capsys.readouterr().out
