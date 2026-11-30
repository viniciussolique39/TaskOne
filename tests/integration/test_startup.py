from pathlib import PureWindowsPath
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch


from server.api.lan import app as lan_app
from server.main import app
from server.startup import require_windows_c


class StartupTests(IsolatedAsyncioTestCase):
    def test_accepts_project_on_c(self) -> None:
        require_windows_c(PureWindowsPath(r"C:\TaskOne"))
        require_windows_c(PureWindowsPath(r"c:\Users\Vinicius\Downloads\TaskOne"))

    def test_rejects_other_drives_and_network_shares(self) -> None:
        for path in (r"D:\TaskOne", r"\\servidor\pasta\TaskOne", r"C:TaskOne"):
            with self.subTest(path=path), self.assertRaisesRegex(RuntimeError, "disco C:"):
                require_windows_c(PureWindowsPath(path))

    async def test_both_apps_block_startup_outside_c(self) -> None:
        for application in (app, lan_app):
            with (
                self.subTest(application=application.title),
                patch("server.startup.IS_WINDOWS", True),
                patch("server.startup.PROJECT_DIRECTORY") as project_directory,
            ):
                project_directory.resolve.return_value = r"D:\TaskOne"
                with self.assertRaisesRegex(RuntimeError, "disco C:"):
                    async with application.router.lifespan_context(application):
                        self.fail("O servidor não deveria iniciar.")
