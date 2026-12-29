import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ingest_private import main


class TestIntake(unittest.TestCase):
    def test_upload(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "source"
            root.mkdir()
            (root / "a").write_bytes(b"abc")
            output = Path(d) / "inventory.json"
            args = ["ingest_private.py", str(root), "--manifest", str(output)]
            with patch.object(sys, "argv", args), patch.object(subprocess, "run") as run:
                main()
                run.assert_not_called()
                self.assertEqual(json.loads(output.read_bytes())[0]["size"], 3)
                with self.assertRaises(FileExistsError):
                    main()
            import hashlib
            key = "raw/golfswing/" + hashlib.sha256(output.read_bytes()).hexdigest() + "/a"
            for size in [3, 2]:
                replies = ['{"Account":"123"}', '{"PublicAccessBlockConfiguration":{"a":true,"b":true,"c":true,"d":true}}',
                           json.dumps({"Contents":[{"Key":key,"Size":size}]})]
                with patch.object(sys, "argv", args[:2]+["--upload","example"]), patch.object(
                        subprocess,"check_output",side_effect=replies), patch.object(subprocess,"run") as run:
                    if size == 3:
                        main()
                        self.assertIn("cp",run.call_args.args[0])
                    else:
                        with self.assertRaises(ValueError):
                            main()
                        self.assertEqual(run.call_count,1)
