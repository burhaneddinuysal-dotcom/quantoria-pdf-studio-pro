"""Crash recovery for in-place saves. Never automatically overwrite an original."""
from pathlib import Path
import shutil, os, tempfile, hashlib

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def protected_replace(source, replace):
    source = Path(source).resolve()
    # Same directory: inherits the source directory access policy; no global temp copy.
    fd, name = tempfile.mkstemp(prefix='.'+source.name+'.quantoria-recovery-', suffix='.pdf', dir=source.parent)
    backup = Path(name)
    try:
        with os.fdopen(fd, 'wb') as dst, source.open('rb') as src:
            shutil.copyfileobj(src, dst, length=1024*1024)
            dst.flush(); os.fsync(dst.fileno())
        if digest(backup) != digest(source):
            raise IOError('Kaynak değişti veya kurtarma kopyası doğrulanamadı.')
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    # On exception or process crash leave recovery copy in place for manual recovery.
    result = replace()
    try:
        backup.unlink(missing_ok=True)
    except OSError:
        pass  # Save succeeded; recovery copy can be cleaned manually.
    return result


def find_recovery_copies(source) -> list[Path]:
    """Return sibling crash-recovery PDF copies left by protected_replace, newest first."""
    src = Path(source).resolve()
    if not src.parent.is_dir():
        return []
    found: list[tuple[float, Path]] = []
    for cand in src.parent.glob(f".{src.name}.quantoria-recovery-*.pdf"):
        try:
            if not cand.is_file():
                continue
            resolved = cand.resolve()
            if resolved == src:
                continue
            st = resolved.stat()
            if st.st_size >= 100:
                found.append((st.st_mtime, resolved))
        except OSError:
            continue
    found.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in found]
