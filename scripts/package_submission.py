"""Package only deliverables; exclude tool installations, caches and credentials."""
from pathlib import Path
import zipfile
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
report=ROOT/'output/pdf/Cloud_Dashboard_Phase2_Report.pdf'
reader=PdfReader(str(report))
assert len(reader.pages)==13
assert sum(len(page.images) for page in reader.pages)==9
target=ROOT/'output/Phase2_Submission.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
    for name in ['README.md','.gitignore','.gitattributes','provided-ui.html','phase1/All_Diets.csv','output/pdf/Cloud_Dashboard_Phase2_Report.pdf']:
        archive.write(ROOT/name,name)
    for directory in ['backend','frontend','tests','scripts','docs','evidence','.github']:
        for path in sorted((ROOT/directory).rglob('*')):
            if not path.is_file() or '__pycache__' in path.parts or path.name=='local.settings.json' or path.suffix=='.pyc':continue
            archive.write(path,path.relative_to(ROOT))
with zipfile.ZipFile(target) as archive:
    assert archive.testzip() is None
    assert len([n for n in archive.namelist() if n.startswith('evidence/') and n.endswith('.png')])==9
    assert not any('/.tools/' in n or '/.deps/' in n or n.endswith('local.settings.json') for n in archive.namelist())
print(f'Created {target}; {target.stat().st_size:,} bytes')
