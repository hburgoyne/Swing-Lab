import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from importlib.util import find_spec

from ingest_swing import ROOT, load, publish, validate


@unittest.skipUnless(find_spec("jsonschema") and find_spec("boto3"), "Install intake-requirements.txt")
class Intake(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT/"examples/swing-v1.json").read_text())
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder/"demo.mp4").write_bytes(b"abc")
        (self.folder/"swing.json").write_text(json.dumps(self.data))

    def test_fixture(self):
        from jsonschema import Draft202012Validator
        Draft202012Validator.check_schema(json.loads((ROOT/"schemas/swing-v1.json").read_text()))
        data, files = load(self.folder)
        with self.assertRaises(ValueError):
            publish(None, "", "", data, files)

    def test_bad_media(self):
        media = self.folder/"demo.mp4"
        media.write_bytes(b"abd")
        with self.assertRaises(ValueError):
            load(self.folder)
        media.unlink()
        media.symlink_to("swing.json")
        with self.assertRaises(ValueError):
            load(self.folder)

    def test_invalid(self):
        for key, value in [("filename", "../x.mp4"), ("fps", 30), ("angle", "front"),
                           ("source_url", "https://example.org/x?key=secret"), ("rights", None)]:
            data = copy.deepcopy(self.data)
            data["views"][0][key] = value
            with self.assertRaises(ValueError):
                validate(data)
        for key, value in [("private_storage", False), ("retain_until", "2000-01-01")]:
            data = copy.deepcopy(self.data)
            data["views"][0]["rights"][key] = value
            with self.assertRaises(ValueError):
                validate(data)

    def test_evidence(self):
        data = self.data
        data["source"] = "reddit"
        with self.assertRaises(ValueError):
            validate(data)
        data["views"][0]["source_url"] = "https://example.org/fixture"
        data["feedback"] = [dict(original_id="demo", source_url="https://example.org/fixture",
            rights=data["views"][0]["rights"], text="Synthetic", author_type="verified_coach",
            expertise_ref=None, confidence=None)]
        with self.assertRaises(ValueError):
            validate(data)
        data["feedback"][0]["expertise_ref"] = "proof"
        validate(data)
        data["sync"] = dict(method="shared_clock", evidence_ref="clock")
        with self.assertRaises(ValueError):
            validate(data)
        data["views"].append(copy.deepcopy(data["views"][0]))
        with self.assertRaises(ValueError):
            validate(data)
        data["views"][1].update(filename="line.mp4", sha256="0"*64, angle="line")
        validate(data)

    def test_publish_and_retry(self):
        from botocore.exceptions import ClientError
        data, files = load(self.folder)
        data["dataset"] = "mock"
        data["views"][0]["rights"]["evidence_ref"] = "mock"
        client = Mock()
        client.get_bucket_location.return_value = {"LocationConstraint": "us-west-2"}
        flags = dict.fromkeys("abcd", True)
        client.get_public_access_block.return_value = {"PublicAccessBlockConfiguration": flags}
        objects = {}

        def write(**kw):
            self.assertEqual(kw["IfNoneMatch"], "*")
            self.assertEqual(kw["ExpectedBucketOwner"], "owner")
            if kw["Key"] in objects:
                raise ClientError({"ResponseMetadata": {"HTTPStatusCode": 412}}, "PutObject")
            body = kw["Body"]
            objects[kw["Key"]] = dict(ChecksumSHA256=kw["ChecksumSHA256"],
                                      ContentLength=len(body if isinstance(body, bytes) else body.read()))

        client.put_object.side_effect = write
        client.head_object.side_effect = lambda **kw: objects[kw["Key"]]
        args = client, "bucket", "owner", data, files
        key = publish(*args)
        self.assertEqual(list(objects), ["raw/v1/submission/"+data["views"][0]["sha256"], key])
        self.assertEqual(publish(*args), key)
        data["club"] = "iron"
        with self.assertRaises(ValueError):
            publish(*args)
        objects.clear()
        client.head_object.side_effect = lambda **kw: {"ChecksumSHA256": "bad"}
        with self.assertRaises(ValueError):
            publish(*args)
        self.assertNotIn(key, objects)
        flags["a"] = False
        with self.assertRaises(ValueError):
            publish(*args)
