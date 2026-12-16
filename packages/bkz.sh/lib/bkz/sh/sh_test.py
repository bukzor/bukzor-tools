"""An effect is traced by default; a query only on request."""

from collections.abc import Iterator

import pytest
from bkz.sh import sh

PS4 = "+ \x1b[36;1m$\x1b[m "


@pytest.fixture(autouse=True)
def default_verbosity() -> Iterator[None]:
    """The caller's $DEBUG must not decide these tests."""
    with sh.verbosity(1):
        yield


class DescribeRun:
    def it_traces_the_command(self, capfd: pytest.CaptureFixture[str]):
        sh.run(("true", "1 2", 3))
        assert capfd.readouterr().err == PS4 + "true '1 2' 3\n"

    def it_raises_on_failure(self):
        with pytest.raises(sh.CalledProcessError) as raised:
            sh.run(("sh", "-c", "exit 33"))
        assert raised.value.returncode == 33

    def it_feeds_input(self):
        sh.run(("sh", "-c", 'read x; test "$x" = ok'), input="ok\n")

    def it_is_silent_when_quiet(self, capfd: pytest.CaptureFixture[str]):
        with sh.quiet():
            sh.run(("true",))
        assert capfd.readouterr().err == ""


class DescribeQuery:
    def it_returns_stdout_less_trailing_newlines(self):
        assert sh.query(("printf", "a\nb\n\n")) == "a\nb"

    def it_is_silent_by_default(self, capfd: pytest.CaptureFixture[str]):
        _ = sh.query(("echo", "ok"))
        assert capfd.readouterr().err == ""

    def it_traces_when_loud(self, capfd: pytest.CaptureFixture[str]):
        with sh.loud():
            _ = sh.query(("echo", "ok"))
        assert capfd.readouterr().err == PS4 + "echo ok\n"

    def it_traces_at_a_named_level(self, capfd: pytest.CaptureFixture[str]):
        _ = sh.query(("echo", "ok"), level=1)
        assert capfd.readouterr().err == PS4 + "echo ok\n"

    def it_raises_on_failure(self):
        with pytest.raises(sh.CalledProcessError):
            _ = sh.query(("false",))


class DescribeLines:
    def it_skips_empty_lines(self):
        assert tuple(sh.lines(("echo", "1\n\n2"))) == ("1", "2")

    def it_skips_comments(self):
        text = "3\n # I have something important to say!\n4\n"
        assert tuple(sh.lines(("echo", text))) == ("3", "4")

    def it_raises_on_failure_after_the_last_line(self):
        lines = sh.lines(("sh", "-c", "echo ok; exit 22"))
        assert next(lines) == "ok"
        with pytest.raises(sh.CalledProcessError) as raised:
            _ = next(lines)
        assert raised.value.returncode == 22

    def it_is_silent_by_default(self, capfd: pytest.CaptureFixture[str]):
        _ = tuple(sh.lines(("echo", "ok")))
        assert capfd.readouterr().err == ""


class DescribeLine:
    def it_returns_the_one_line(self):
        assert sh.line(("echo", "ok")) == "ok"

    def it_checks_for_errors(self):
        with pytest.raises(sh.CalledProcessError) as raised:
            _ = sh.line(("sh", "-c", "echo ok; exit 22"))
        assert raised.value.returncode == 22

    def it_fails_on_zero_lines(self):
        with pytest.raises(sh.LessThanOneError):
            _ = sh.line(("true", "zero results"))

    def it_fails_on_more_than_one_line(self):
        with pytest.raises(sh.MoreThanOneError):
            _ = sh.line(("seq", "2"))


class DescribeTimeout:
    def it_stops_a_run(self):
        with pytest.raises(sh.TimeoutExpired) as raised:
            sh.run(("sleep", 9999), timeout=0.01)
        assert str(raised.value).startswith("Command '('sleep', '9999')' timed out")

    def it_stops_a_query(self):
        with pytest.raises(sh.TimeoutExpired):
            _ = sh.query(("sleep", 9999), timeout=0.01)


class DescribeUniq:
    def it_suppresses_repeated_messages(self, capfd: pytest.CaptureFixture[str]):
        with sh.uniq():
            sh.info("1")
            sh.debug("2")
            sh.info("1")
            sh.debug("3")
            sh.info("2")
        sh.info("1")
        assert capfd.readouterr().err == "1\n2\n3\n1\n"


class DescribeRedirect:
    def it_sends_one_fd_to_another(self, capfd: pytest.CaptureFixture[str]):
        with sh.redirect(sh.STDOUT, sh.STDERR):
            sh.run(("echo", "to err"))
        sh.run(("echo", "to out"))
        result = capfd.readouterr()
        assert result.out == "to out\n"
        assert "to err\n" in result.err

    def it_traces_as_exec_when_loud(self, capfd: pytest.CaptureFixture[str]):
        with sh.loud(), sh.redirect(sh.STDOUT, sh.STDERR) as saved:
            pass
        err = capfd.readouterr().err
        assert err == (
            PS4 + f"exec {saved}>&1 1>&2\n" + PS4 + f"exec 1>&{saved} {saved}>&-\n"
        )


class DescribeJson:
    def it_parses_one_value(self):
        assert sh.json(("echo", '{"a": "b", "c": 3}')) == {"a": "b", "c": 3}

    def it_is_none_for_no_output(self):
        assert sh.json(("true",)) is None

    def it_is_silent_by_default(self, capfd: pytest.CaptureFixture[str]):
        _ = sh.json(("echo", "1"))
        assert capfd.readouterr().err == ""


class DescribeJq:
    def it_handles_blank_lines(self):
        assert tuple(sh.jq(("echo", "1\n\n2"))) == (1, 2)

    def it_handles_commented_lines(self):
        assert tuple(sh.jq(("echo", "1\n#2\n3"))) == (1, 3)

    def it_throws_on_error(self):
        with pytest.raises(ValueError) as raised:
            _ = tuple(sh.jq(("echo", "wut")))
        assert raised.value.args == ("bad JSON: 'wut'",)


class DescribeSuccess:
    def it_reports_the_exit(self):
        assert sh.success(("true",))
        assert not sh.success(("false",))
        assert sh.success(("false",), returncode=1)

    def it_is_silent_by_default(self, capfd: pytest.CaptureFixture[str]):
        _ = sh.success(("true",))
        assert capfd.readouterr().err == ""
