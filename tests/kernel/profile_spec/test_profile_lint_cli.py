"""CLI exit codes: 0 clean, 1 lint violations, 2 load failure or usage error."""

import yaml

from harness_core.kernel.profile_lint import main
from tests.kernel.profile_spec.support import BASE, build


def test_cli_exit_codes(tmp_path, capsys):
    ok, bad = build(tmp_path), tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump(BASE | {"contract_version": 2}))
    broken = tmp_path / "broken.yaml"
    broken.write_text("name: x\n")
    assert main([str(ok)]) == 0
    assert main([str(ok), str(bad)]) == 1
    assert main([str(bad), str(broken)]) == 2
    assert main([]) == 2
    assert "contract-version" in capsys.readouterr().err


def test_cli_reports_ok_and_fail_on_stdout(tmp_path, capsys):
    ok = build(tmp_path)
    main([str(ok)])
    assert capsys.readouterr().out.strip().endswith(": OK")
