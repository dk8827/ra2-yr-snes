"""Use synthetic archives. Never fetch sources or depend on a populated local cache."""
from hashlib import sha256
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from builder import port, upstream


class DependencyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "cache"
        self.lock = self.root / "pins"
        self.payload = b"int Sample::Fn(void) const {return 4;}\n"
        self.lock.write_text(sha256(self.payload).hexdigest() + "  src/item.cpp\n")
        ctx = patch.multiple(upstream, LOCK=self.lock, CACHE=self.cache)
        ctx.start()
        self.addCleanup(ctx.stop)

    def download(self, args, **kwargs):
        with tarfile.open(args[-1], "w:gz") as tar:
            for name in ("src/item.cpp", "../unwanted", "extra.cpp"):
                member = tarfile.TarInfo(f"ra2-decomp-{upstream.REVISION}/{name}")
                member.size = len(self.payload)
                tar.addfile(member, io.BytesIO(self.payload))

    def test_cold_and_offline(self):
        with patch("subprocess.run", side_effect=self.download) as fetch:
            self.assertIsNone(upstream.prepare(check=True))
            with self.assertRaisesRegex(ValueError, "cache missing"):
                upstream.prepare(offline=True)
            fetch.assert_not_called()
            first = upstream.prepare()
            self.assertEqual(first, {"src/item.cpp": self.payload.decode()})
            self.assertEqual(first, upstream.prepare(offline=True))
            self.assertEqual(first, upstream.prepare(self.cache, offline=True))
            self.assertEqual(fetch.call_count, 1)
        self.assertEqual({x.relative_to(self.cache).as_posix() for x in self.cache.rglob("*")},
                         {"src", "src/item.cpp"})
        self.assertFalse((self.root / "unwanted").exists())

    def test_bad_source_never_accepted(self):
        self.payload += b"unexpected"
        with patch("subprocess.run", side_effect=self.download):
            with self.assertRaisesRegex(ValueError,"checksum mismatch"):
                upstream.prepare()
            self.assertFalse(self.cache.exists())
        (self.cache / "src").mkdir(parents=True)
        with patch("subprocess.run") as fetch:
            with self.assertRaisesRegex(ValueError, "Missing ra2-decomp"):
                upstream.prepare(self.cache)
            (self.cache/"src/item.cpp").write_bytes(self.payload)
            with self.assertRaisesRegex(ValueError,"checksum mismatch"):
                upstream.prepare(offline=True)
            fetch.assert_not_called()

    def test_tactical_signatures(self):
        for prefix in ("static inline int ", "AbstractClass *", "FireErrorType ", "UrgencyType "):
            fn=prefix+"Sample::Fn(void) {return 0;}"
            self.assertEqual(port.method(fn,"Sample::Fn"),fn)
        with self.assertRaises(ValueError):
            port.method("intSample::Fn(void) {return 0;}","Sample::Fn")

    def test_select_definition(self):
        first = "int Sample::Fn(void) const {if(true){return 4;} return 0;}"
        self.assertEqual(port.method(first,"Sample::Fn"), first)
        pair = first+"\nint Sample::Fn(int arg) {return arg;}"
        self.assertEqual(port.method(pair,"Sample::Fn","void"), first)
        with self.assertRaises(ValueError):
            port.method(pair, "Sample::Fn")
        with self.assertRaises(ValueError):
            port.method(first[:-1], "Sample::Fn")
        with self.assertRaises(ValueError):
            port.translate("int Fn(){return x->pcOnly;}", "int Fn(void)", [])
