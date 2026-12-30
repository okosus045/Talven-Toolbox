"""Synthetic static formats and explicit new-copy safety. No inspected file executed."""
import subprocess,json,tempfile,sys,struct,zlib,hashlib,zipfile
from pathlib import Path
exe=sys.argv[1]
subprocess.run([exe,'--self-test'],check=True)
def chunk(k,p):
    return struct.pack('>I',len(p))+k+p+struct.pack('>I',zlib.crc32(k+p)&0xffffffff)
png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00\x00\x00\x00'))+chunk(b'IEND',b'')
with tempfile.TemporaryDirectory() as td:
    folder=Path(td)
    source=folder/'image.bin';source.write_bytes(png)
    copy=folder/'image.png'
    r=subprocess.run([exe,str(source),'--json','--copy',str(copy)],capture_output=True,check=True)
    d=json.loads(r.stdout);assert d['format']=='PNG' and d['copy_allowed'] and copy.read_bytes()==source.read_bytes()==png
    assert hashlib.sha256(png).hexdigest().encode() in r.stderr
    assert subprocess.run([exe,str(source),'--copy',str(copy)],capture_output=True).returncode==2
    archive=folder/'unsafe.zip'
    with zipfile.ZipFile(archive,'w') as z:z.writestr('../outside.txt','synthetic')
    d=json.loads(subprocess.check_output([exe,str(archive),'--json']));assert d['status']=='suspect' and not d['copy_allowed']
    office=folder/'doc.bin'
    with zipfile.ZipFile(office,'w') as z:z.writestr('[Content_Types].xml','synthetic');z.writestr('word/document.xml','synthetic')
    d=json.loads(subprocess.check_output([exe,str(office),'--json']));assert d['format']=='DOCX'
    gif=folder/'gif.bin';gif.write_bytes(b'GIF89a\x01\x00\x01\x00\x00\x00\x00;')
    assert json.loads(subprocess.check_output([exe,str(gif),'--json']))['format']=='GIF'
    pdf=folder/'doc.pdf';pdf.write_bytes(b'%PDF-1.4\nstartxref\n0\n%%EOF\n')
    assert json.loads(subprocess.check_output([exe,str(pdf),'--json']))['format']=='PDF'
    report=folder/'report.json'
    subprocess.run([exe,str(source),'--output',str(report)],check=True)
    assert subprocess.run([exe,str(source),'--output',str(report)],capture_output=True).returncode==2
    assert td not in report.read_text()
print('Static PNG/ZIP/OOXML/GIF/PDF, SHA256 copy/no-overwrite and report checks passed')
