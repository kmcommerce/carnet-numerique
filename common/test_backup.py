import os
import subprocess
from pathlib import Path
from django.conf import settings
from django.test import SimpleTestCase


class BackupScriptTests(SimpleTestCase):
    def setUp(self):
        self.script = Path(settings.BASE_DIR) / "scripts" / "backup_db.sh"

    def test_script_exists_and_executable(self):
        self.assertTrue(self.script.exists())
        self.assertTrue(os.access(self.script, os.X_OK))

    def test_script_syntax_valid(self):
        r = subprocess.run(["bash", "-n", str(self.script)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_script_dumps_and_uploads(self):
        text = self.script.read_text()
        self.assertIn("pg_dump", text)
        self.assertIn("gcloud storage cp", text)
        self.assertIn("carnet-numerique-2026-carnet-backups", text)
