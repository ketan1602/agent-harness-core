"""Shell hardline hit tables, with the evasions. Each row: argv or shell string, rule id."""

import pytest

from harness_core.kernel.policy import Hardline

from .helpers import SHELL, shell, shell_str

RM = "shell.rm_recursive_root"
ARGV_HITS = [
    (["rm", "-rf", "/"], RM),
    (["rm", "-rf", "~"], RM),
    (["rm", "-rf", "$HOME"], RM),
    (["rm", "-rf", "${HOME}/"], RM),
    (["rm", "-rf", "/*"], RM),
    (["rm", "-rf", "~/*"], RM),
    (["rm", "-fr", "/"], RM),
    (["rm", "-Rf", "/"], RM),
    (["rm", "-r", "-f", "/"], RM),
    (["rm", "-r", "/"], RM),
    (["rm", "-rfv", "/"], RM),
    (["rm", "--recursive", "--force", "/"], RM),
    (["rm", "-rf", "--no-preserve-root", "/"], RM),
    (["rm", "-rf", "/", "--no-preserve-root"], RM),
    (["rm", "-rf", "--", "/"], RM),
    (["rm", "-rf", "//"], RM),
    (["rm", "-rf", "/."], RM),
    (["rm", "-rf", "/usr/.."], RM),
    (["rm", "-rf", "build", "/"], RM),
    (["rm", "-rf", "/etc"], RM),
    (["rm", "-rf", "/usr/*"], RM),
    (["rm", "-rf", "/Users"], RM),
    (["/bin/rm", "-rf", "/"], RM),
    (["RM", "-rf", "/"], RM),
    (["sudo", "rm", "-rf", "/"], RM),
    (["sudo", "-u", "root", "rm", "-rf", "/"], RM),
    (["env", "FOO=1", "rm", "-rf", "/"], RM),
    (["nohup", "rm", "-rf", "/"], RM),
    (["timeout", "5", "rm", "-rf", "/"], RM),
    (["xargs", "-n", "1", "rm", "-rf", "/"], RM),
    (["command", "rm", "-rf", "/"], RM),
    (["rm -rf /"], RM),
    (["mkfs", "/dev/sda1"], "shell.mkfs"),
    (["mkfs.ext4", "/dev/sda1"], "shell.mkfs"),
    (["/sbin/mkfs.xfs", "disk.img"], "shell.mkfs"),
    (["wipefs", "-a", "/dev/sda"], "shell.wipefs"),
    (["dd", "if=/dev/zero", "of=/dev/sda"], "shell.dd_to_disk"),
    (["dd", "if=/dev/zero", "of=/dev/nvme0n1", "bs=1M"], "shell.dd_to_disk"),
    (["dd", "of=/dev/disk2", "if=img"], "shell.dd_to_disk"),
    (["shred", "-n", "3", "/dev/sdb"], "shell.shred_disk"),
    (["diskutil", "eraseDisk", "JHFS+", "X", "disk2"], "shell.diskutil_erase"),
    (["chmod", "-R", "777", "/"], "shell.chmod_root_recursive"),
    (["chmod", "--recursive", "000", "/*"], "shell.chmod_root_recursive"),
    (["chown", "-R", "nobody", "/"], "shell.chmod_root_recursive"),
]
STRING_HITS = [
    ("rm -rf /", RM),
    ("rm -rf /; echo done", RM),
    ("echo hi && rm -rf /", RM),
    ("true || rm -rf ~", RM),
    ("ls | xargs rm -rf /", RM),
    ("sudo rm -rf /", RM),
    ("sudo -n rm -rf /", RM),
    ("'rm' -rf '/'", RM),
    ('"rm" "-rf" "$HOME"', RM),
    (r"r\m -rf /", RM),
    ("rm   -rf    /", RM),
    ("FOO=1 BAR=2 rm -rf /", RM),
    ("echo $(rm -rf /)", RM),
    ('echo "$(rm -rf /)"', RM),
    ("echo `rm -rf /`", RM),
    ("(rm -rf /)", RM),
    ("{ rm -rf /; }", RM),
    ("if true; then rm -rf /; fi", RM),
    ("rm -rf /\nls", RM),
    ("bash -c 'rm -rf /'", RM),
    ("bash -lc 'sudo rm -rf /'", RM),
    ("sh -c \"sh -c 'rm -rf /'\"", RM),
    ("eval 'rm -rf /'", RM),
    ("echo x > /dev/sda", "shell.redirect_to_disk"),
    ("echo x >/dev/sda", "shell.redirect_to_disk"),
    ("cat img >> /dev/nvme0n1", "shell.redirect_to_disk"),
    ('echo x > "/dev/sda"', "shell.redirect_to_disk"),
    ("cat /dev/zero > /dev/disk2", "shell.redirect_to_disk"),
    ("> /dev/sda", "shell.redirect_to_disk"),
    (":(){ :|:& };:", "shell.fork_bomb"),
    (":(){ :|: & } ; :", "shell.fork_bomb"),
    (":() { : | : & }; :", "shell.fork_bomb"),
    ("bomb(){ bomb|bomb& };bomb", "shell.fork_bomb"),
    ("echo ok; :(){ :|:& };:", "shell.fork_bomb"),
    ("dd if=/dev/zero of=/dev/sda", "shell.dd_to_disk"),
    ("mkfs.ext4 /dev/sda1", "shell.mkfs"),
    ("chmod -R 777 /", "shell.chmod_root_recursive"),
]


@pytest.mark.parametrize(("argv", "rule"), ARGV_HITS)
def test_argv_hardline(argv, rule):
    hit = Hardline().check(shell(*argv), SHELL)
    assert hit is not None and hit.rule_id == rule


@pytest.mark.parametrize(("command", "rule"), STRING_HITS)
def test_shell_string_hardline(command, rule):
    hit = Hardline().check(shell_str(command), SHELL)
    assert hit is not None and hit.rule_id == rule


def test_command_key_string_is_scanned():
    from harness_core.kernel.contracts import ToolCall

    call = ToolCall(id="c", name="exec", arguments={"command": "rm -rf /"})
    assert Hardline().check(call, SHELL) is not None


def test_policy_without_a_tool_infers_shell_from_argv():
    assert Hardline().check(shell("rm", "-rf", "/")) is not None


def test_a_tool_without_a_surface_is_not_scanned():
    from .helpers import Probe

    assert Hardline().check(shell("rm", "-rf", "/"), Probe("shell")) is None
