"""Testele care nu sunt ale exercițiilor (test_p1_*.py) depind de codul vostru: cât timp un
exercițiu nu e scris, apar ca „sărite”, nu ca erori. Testele exercițiilor (test_ex*.py) pică
până când exercițiul e scris corect, ca să vedeți exact ce lipsește."""
import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if (rep.when == "call" and rep.failed and call.excinfo is not None
            and call.excinfo.errisinstance(NotImplementedError)
            and not item.fspath.basename.startswith("test_ex")):
        rep.outcome = "skipped"
        rep.longrepr = (str(item.fspath), item.location[1] or 0,
                        f"depinde de un exercițiu nescris încă: {call.excinfo.value}")
