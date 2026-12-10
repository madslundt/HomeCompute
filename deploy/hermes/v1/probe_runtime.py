"""Offline integration gates against the installed candidate, without credentials."""
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
import importlib.metadata
import os
import stat
import tempfile
from unittest.mock import AsyncMock, Mock, patch


@contextmanager
def environment(**values):
    previous = {key: os.environ.get(key) for key in values}
    for key, value in values.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


async def check_authority(home, ledger, foreign):
    from gateway.run_runtime import _build_profile_authority

    persistence = SimpleNamespace(scope=SimpleNamespace(profile_dir=home))
    registry = Mock()
    runner = SimpleNamespace(session_authorities=registry, session_runtime_descriptor={'instance_id': 'synthetic'})
    authority = SimpleNamespace()
    with (
        patch('gateway.run._profile_runtime_scope', return_value=nullcontext()),
        patch('gateway.run_runtime.open_profile_store', return_value=persistence),
        patch('persistence_assembly.store_location', return_value=ledger) as location,
        patch('persistence_assembly.open_persistence', return_value=persistence),
        patch('gateway.session_authority.initialize_session_authority', new=AsyncMock(return_value=authority)),
    ):
        assert await _build_profile_authority(runner, 'default', home, register=True) is authority
        registry.replace.assert_called_once_with(home, authority)
        registry.reset_mock()
        location.return_value = foreign
        try:
            await _build_profile_authority(runner, 'default', home, register=True)
        except RuntimeError as error:
            assert 'does not belong to the reserved profile' in str(error)
        else:
            raise AssertionError('foreign ledger was admitted')
        registry.add.assert_not_called()


def main():
    from hermes_cli import __version__
    assert __version__ == '1.0.0', __version__
    import sys
    assert sys.version_info[:2] == (3, 14), sys.version
    assert importlib.metadata.version('browser-harness') == '0.1.13'
    assert importlib.metadata.version('PyYAML') == '6.0.3'

    # The privacy hook must return before inspecting any request or agent data.
    from agent.agent_runtime_helpers import dump_api_request_debug
    class Unreadable:
        def __getattribute__(self, name):
            raise AssertionError('request dump inspected private data')
    assert dump_api_request_debug(Unreadable(), Unreadable(), reason='synthetic') is None

    from gateway.status import _get_pid_path, _get_runtime_status_path
    with tempfile.TemporaryDirectory() as directory, environment(HERMES_HOME=directory):
        assert _get_pid_path() == Path(directory) / 'runtime/gateway.pid'
        assert _get_runtime_status_path() == Path(directory) / 'runtime/gateway_state.json'

    from gateway.restart import EXTERNAL_GATEWAY_SUPERVISOR_ENV
    from gateway.run_shutdown import _resolve_gateway_exit_verdict
    runner = SimpleNamespace(should_exit_with_failure=False, exit_code=None, _restart_requested=False)
    with environment(**{EXTERNAL_GATEWAY_SUPERVISOR_ENV: '1'}):
        try:
            _resolve_gateway_exit_verdict(runner, True)
        except SystemExit as exc:
            assert exc.code == 79, exc.code
        else:
            raise AssertionError('unplanned supervised stop lost recovery exit code')

    # Exercise upstream's new proxy implementation rather than layering the old
    # private-httpx patch over it. No client is connected to a socket.
    from tools.mcp.connection import sdk_httpx
    from tools.mcp.transport import _mcp_proxy_mounts
    import asyncio
    proxy_environment = dict(HTTP_PROXY='', HTTPS_PROXY='http://10.200.0.1:3128',
                             ALL_PROXY='', NO_PROXY='', http_proxy=None,
                             https_proxy=None, all_proxy=None, no_proxy=None)
    with environment(**proxy_environment):
        routes = _mcp_proxy_mounts(sdk_httpx(), 'https://remote.example/mcp', True, None)
        assert routes and 'https://' in routes
        transport = routes['https://']
        assert type(transport).__name__ == '_BodyCapTransport'
        assert type(transport._inner._pool).__name__ == 'AsyncHTTPProxy'
        for transport in routes.values():
            asyncio.run(transport.aclose())

    from tools.browser_use_cli import browser_exec_available, _code_url_verdict
    from browser.session_cdp import set_live_cdp_override
    assert browser_exec_available(), 'pinned harness unavailable'
    # This is an off-host CDP deployment; upstream deliberately trusts a local
    # on-device browser differently. The raw override does not open a socket.
    set_live_cdp_override('ws://172.18.0.1:18810/devtools/browser/homecompute')
    try:
        verdict = _code_url_verdict('navigate("http://127.0.0.1/")')
        assert verdict.blocked, 'private URL literal admitted'
    finally:
        set_live_cdp_override(None)
    # Exercise the real NOFOLLOW/flock and Unix peer checks with the managed
    # layout. The fixture has a legacy alias and a separately private control
    # directory; no real Hermes home is touched by this test.
    from gateway import homecompute_paths
    from gateway.runtime_ownership import ProfileOwnership, OwnershipConflict, process_ownership
    from gateway.control_socket import GatewayControlServer
    from hermes_cli.gateway_runtime_discovery import connect_private, DiscoveryError
    from persistence.sqlite.authority._runtime_ends import _assert_profile_unowned
    with tempfile.TemporaryDirectory() as directory:
        home = (Path(directory) / 'home').resolve(); home.mkdir(mode=0o770)
        home.chmod(0o3770)
        runtime = home / 'runtime'
        runtime.mkdir(mode=0o770)
        runtime.chmod(0o2770)
        (home / 'gateway.lock').symlink_to('runtime/gateway.lock')
        previous = homecompute_paths.MANAGED_HOME
        homecompute_paths.MANAGED_HOME = home
        first, second = process_ownership, ProfileOwnership()
        try:
            state = home / 'state.db'
            (home / 'runtime/state.db').write_bytes(b'synthetic ledger')
            state.symlink_to('runtime/state.db')
            assert homecompute_paths.database_home(state) == home
            assert homecompute_paths.database_home(home / 'runtime/state.db') == home
            foreign = Path(directory).resolve() / 'foreign'; foreign.mkdir()
            (foreign / 'state.db').write_bytes(b'foreign ledger')
            state.unlink(); state.symlink_to(foreign / 'state.db')
            assert homecompute_paths.database_home(state) != home
            assert homecompute_paths.database_home(home / 'runtime/state.db') != home
            state.unlink(); state.symlink_to('runtime/state.db')
            asyncio.run(check_authority(home, state, foreign / 'state.db'))
            if sys.platform == 'linux':
                from persistence.sqlite._holder import _secure_state_db_files
                ledger = runtime / 'state.db'
                ledger.chmod(0o600)
                _secure_state_db_files(ledger)
                assert stat.S_IMODE(ledger.stat().st_mode) == 0o660
                state.unlink(); state.symlink_to(foreign / 'state.db')
                try:
                    _secure_state_db_files(ledger)
                except PermissionError:
                    pass
                else:
                    raise AssertionError('unexpected ledger alias was accepted')
                finally:
                    state.unlink(); state.symlink_to('runtime/state.db')
            first.reserve([home])
            _assert_profile_unowned(SimpleNamespace(db_path=runtime / 'state.db'))
            try:
                second.reserve([home])
            except OwnershipConflict:
                pass
            else:
                raise AssertionError('second owner acquired the managed lock')
            first.release(home)
            second.reserve([home])
            second.release(home)

            async def check_control():
                server = GatewayControlServer(home=home)
                assert await server.start(), 'private control listener unavailable'
                try:
                    peer = await asyncio.to_thread(connect_private, home, 2)
                    peer.close()
                    # Let the server observe EOF before asyncio tears down transports.
                    await asyncio.sleep(0.1)
                    control = homecompute_paths.control_home(home)
                    control.chmod(0o777)
                    try:
                        connect_private(home, 2)
                    except DiscoveryError:
                        pass
                    else:
                        raise AssertionError('unsafe control directory admitted')
                    finally:
                        control.chmod(0o700)
                finally:
                    await server.stop()
            asyncio.run(check_control())
        finally:
            first.release(home); second.release(home)
            homecompute_paths.MANAGED_HOME = previous
    print('PASS: version, Python, privacy, runtime paths, recovery, MCP proxy, browser, session authority, lock ownership and private control')


if __name__ == '__main__':
    main()
