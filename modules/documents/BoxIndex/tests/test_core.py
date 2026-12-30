import unittest,tempfile,json,subprocess,sys
from pathlib import Path
from boxindex.core import empty,updated,validate,read,save,search,labels
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name);self.d=updated(empty(),box="BOX_1")
        self.item={"id":"i1","name":"Синий шар","qty":2,"category":"Toys","box":"BOX_1"}
    def tearDown(self):self.tmp.cleanup()
    def test_empty(self):self.assertEqual(validate(empty()),empty())
    def test_add(self):self.assertEqual(updated(self.d,item=self.item)["items"],[self.item])
    def test_update(self):
        d=updated(self.d,item=self.item);r=updated(d,item={**self.item,"qty":9})
        self.assertEqual(r["items"][0]["qty"],9);self.assertEqual(d["items"][0]["qty"],2)
    def test_box_duplicate(self):
        with self.assertRaises(ValueError):updated(self.d,box="box_1")
    def test_bad_box(self):
        with self.assertRaises(ValueError):updated(self.d,box="../bad")
    def test_unknown_box(self):
        with self.assertRaises(ValueError):updated(self.d,item={**self.item,"box":"x"})
    def test_bad_id(self):
        with self.assertRaises(ValueError):updated(self.d,item={**self.item,"id":"ID 2"})
    def test_duplicate_id_case(self):
        with self.assertRaises(ValueError):updated(updated(self.d,item=self.item),item={**self.item,"id":"I1"})
    def test_qty(self):
        for n in (False,0,-1,1.3,1000001):
            with self.subTest(n=n),self.assertRaises(ValueError):updated(self.d,item={**self.item,"qty":n})
    def test_control(self):
        with self.assertRaises(ValueError):updated(self.d,item={**self.item,"name":"A\nB"})
    def test_empty_name(self):
        with self.assertRaises(ValueError):updated(self.d,item={**self.item,"name":" "})
    def test_extra(self):
        with self.assertRaises(ValueError):validate({**self.d,"extra":True})
    def test_schema_bool(self):
        with self.assertRaises(ValueError):validate({**self.d,"schema":True})
    def test_roundtrip(self):
        d=updated(self.d,item=self.item);save(self.p/"a.json",d);self.assertEqual(read(self.p/"a.json"),d)
    def test_no_overwrite(self):
        f=self.p/"a.json";f.write_bytes(b"sentinel")
        with self.assertRaises(FileExistsError):save(f,self.d)
        self.assertEqual(f.read_bytes(),b"sentinel")
    def test_labels(self):
        f=self.p/"b.svg";labels(f,updated(self.d,item=self.item));self.assertIn("BOX_1",f.read_text());self.assertNotIn("Toys",f.read_text());self.assertNotIn("i1",f.read_text())
        with self.assertRaises(FileExistsError):labels(f,self.d)
    def test_search(self):
        d=updated(self.d,item=self.item)
        self.assertEqual(len(search(d,"СИНИЙ")),1);self.assertEqual(search(d,"missing"),[])
    def test_duplicate_json(self):
        f=self.p/"x";f.write_text('{"schema":1,"schema":1,"boxes":[],"items":[]}')
        with self.assertRaises(ValueError):read(f)
    def test_size(self):
        f=self.p/"x";f.write_bytes(b" "* (4*1024*1024+1))
        with self.assertRaises(ValueError):read(f)
    def test_cli(self):
        a,b,c=(self.p/x for x in ("a.json","b.json","c.json"))
        for args in (["new",str(a)],["add-box",str(a),str(b),"A"],["item",str(b),str(c),"x","hat","2","Clothes","A"]):subprocess.run([sys.executable,"-m","boxindex"]+args,check=True)
        out=subprocess.check_output([sys.executable,"-m","boxindex","search",str(c),"hat"])
        self.assertEqual(json.loads(out)[0]["qty"],2);self.assertEqual(read(a),empty())
if __name__=="__main__":unittest.main()
