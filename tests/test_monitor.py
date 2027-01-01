import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from netcore.__main__ import Target, load_config, probe, connect_db, save_sample, summary, html_report, main, write_private

class NetcoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = Target("Local", "127.0.0.1", "tcp", 8765)
    def tearDown(self):
        self.temp.cleanup()
    def cfg(self, entries, **kwargs):
        path = self.root/"targets.json"
        path.write_text(json.dumps({"targets":entries,**kwargs}))
        return path
    def test_config(self):
        targets,interval,timeout = load_config(self.cfg([self.target.__dict__]))
        self.assertEqual(targets,[self.target]); self.assertEqual((interval,timeout),(60,2))
    def test_reject_cidr(self):
        with self.assertRaises(ValueError):
            load_config(self.cfg([dict(self.target.__dict__,address="192.0.2.0/24")]))
    def test_reject_multicast(self):
        with self.assertRaises(ValueError):
            load_config(self.cfg([dict(self.target.__dict__,address="224.0.0.1")]))
    def test_reject_bad_port(self):
        with self.assertRaises(ValueError):
            load_config(self.cfg([dict(self.target.__dict__,port=99999)]))
    def test_reject_duplicate(self):
        with self.assertRaises(ValueError):
            load_config(self.cfg([self.target.__dict__,self.target.__dict__]))
    def test_bad_interval(self):
        with self.assertRaises(ValueError):
            load_config(self.cfg([self.target.__dict__],interval_sec=0))
    def test_tcp_success(self):
        with patch("netcore.__main__.socket.create_connection") as connect:
            self.assertEqual(probe(self.target)[0],"up")
            connect.assert_called_once_with(("127.0.0.1",8765),timeout=2)
    def test_refused(self):
        with patch("netcore.__main__.socket.create_connection",side_effect=ConnectionRefusedError):
            self.assertEqual(probe(self.target)[0],"down")
    def test_icmp(self):
        with patch("netcore.__main__.sys.platform","linux"), patch("netcore.__main__.subprocess.run",return_value=MagicMock(returncode=0)) as run:
            self.assertEqual(probe(Target("Ping","127.0.0.1","icmp"))[0],"up")
            self.assertEqual(run.call_args.args[0][-1],"127.0.0.1")
    def test_history(self):
        db=connect_db(self.root/"monitor.sqlite3")
        try:
            save_sample(db,self.target,"up",1.3,"")
            save_sample(db,self.target,"down",None,"")
            save_sample(db,self.target,"error",None,"")
            row=summary(db,[self.target])[0]
            self.assertEqual(row["availability_pct"],50.0)
            self.assertEqual(row["changes"],2)
            self.assertEqual(row["state"],"error")
        finally: db.close()
    def test_report_escape(self):
        db=connect_db(self.root/"monitor.sqlite3")
        try:
            row=summary(db,[Target("<script>alert(1)</script>","127.0.0.1","tcp",1)])
            result=html_report(row)
            self.assertIn("&lt;script&gt;",result)
            self.assertNotIn("<script>",result)
        finally: db.close()
    def test_cli_loopback(self):
        # Actual TCP connection on an ephemeral local-only listener.
        with socket.socket() as service:
            service.bind(("127.0.0.1",0)); service.listen(3)
            target=dict(self.target.__dict__,port=service.getsockname()[1])
            config=self.cfg([target])
            args=["--config",str(config),"--data-dir",str(self.root/"data")]
            self.assertEqual(main(["run","--once"]+args),0)
            output=self.root/"report.json"
            self.assertEqual(main(["report","--format","json","--output",str(output)]+args),0)
            self.assertEqual(json.loads(output.read_text())[0]["state"],"up")
    def test_private_output(self):
        path=self.root/"report.html"
        write_private(path,"test")
        self.assertEqual(path.read_text(),"test")
        if __import__("os").name=="posix": self.assertEqual(path.stat().st_mode & 0o777, 0o600)

if __name__ == "__main__":
    unittest.main()
