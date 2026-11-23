"""Check Zenodo's checksum and safely extract the selected official archive."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import stat
import zipfile

ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/'data/livingbim/L3_C102.zip'
DEST=ROOT/'data/livingbim/extracted'
EXPECTED='12a1a6709b959826baa72b67b98fc3c5'


def extract():
    digest=hashlib.md5(usedforsecurity=False)
    with ARCHIVE.open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''): digest.update(chunk)
    actual=digest.hexdigest()
    if actual != EXPECTED: raise ValueError(f'Archive checksum mismatch: {actual}')
    with zipfile.ZipFile(ARCHIVE) as z:
        entries=z.infolist(); names=set()
        if sum(i.file_size for i in entries)>12_000_000_000: raise ValueError('Archive expands beyond 12 GB limit')
        for info in entries:
            path=PurePosixPath(info.filename)
            if path.is_absolute() or '..' in path.parts or '\\' in info.filename or info.filename in names:
                raise ValueError(f'Unsafe or duplicate archive path: {info.filename}')
            if stat.S_ISLNK(info.external_attr >> 16): raise ValueError(f'Symlink in archive: {info.filename}')
            names.add(info.filename)
        DEST.mkdir(parents=True,exist_ok=True)
        for info in entries:
            target=DEST.joinpath(*PurePosixPath(info.filename).parts)
            # Existing symlink anywhere in the output path must not redirect writes.
            if any(p.is_symlink() for p in (target,*target.parents) if p!=DEST.parent):
                raise ValueError(f'Symlink in extraction path: {target}')
            if target.exists() and not info.is_dir():
                raise FileExistsError(f'Refusing to overwrite {target}')
        z.extractall(DEST)
        manifest={'archive_md5':actual,'total_files':sum(not i.is_dir() for i in entries),
                  'uncompressed_bytes':sum(i.file_size for i in entries),
                  'files':[{'name':i.filename,'size':i.file_size} for i in entries if not i.is_dir()]}
    scan = DEST/'L3_C102'/'L3_C102.pts'
    h = hashlib.sha256()
    with scan.open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''): h.update(chunk)
    manifest['scan_sha256'] = h.hexdigest()
    (DEST/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

if __name__=='__main__':
    result=extract();print(f"Extracted {result['total_files']} files, {result['uncompressed_bytes']:,} bytes; MD5 {result['archive_md5']}")
