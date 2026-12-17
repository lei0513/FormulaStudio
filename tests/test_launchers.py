"""Exercise cmd.exe, including the workspace's Unicode and ampersand path."""
import os
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
HAS_VENV=(ROOT/'.venv'/'Scripts'/'pythonw.exe').is_file()

@unittest.skipUnless(os.name=='nt','Windows batch launcher')
class LauncherTests(unittest.TestCase):
    def test_installer_dry_run_from_another_directory(self):
        launcher=ROOT/'安装运行环境.bat'
        result=subprocess.run(f'cmd.exe /d /s /c ""{launcher}" --check"',cwd=ROOT.parent,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout.decode('gbk',errors='replace'))
        self.assertIn(b'Python 3.12 check OK',result.stdout)
    @unittest.skipUnless(HAS_VENV,'需要本地 .venv 才能验证启动脚本')
    def test_startup_check_from_another_directory(self):
        launcher=ROOT/'启动程序.bat'
        command=f'cmd.exe /d /s /c ""{launcher}" --check"'
        result=subprocess.run(command,cwd=ROOT.parent,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout.decode('gbk',errors='replace'))
        self.assertIn(b'Startup check OK',result.stdout)
