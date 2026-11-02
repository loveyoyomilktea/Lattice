"""Compile the actual std-only inline mailbox, without Cargo/dependencies."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]
source = ROOT / 'vendor/nautilus-trader/crates/common/src/cache/database.rs'
text = source.read_text()
assert 'pub mod protection_checkpoint {' in text, 'native nonblocking mailbox missing'
module = text[text.index('pub mod protection_checkpoint {'):]
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / 'mailbox.rs').write_text(module)
    subprocess.run(['rustc', '--edition=2024', '--test', str(path / 'mailbox.rs'), '-o', str(path / 'tests')], check=True)
    subprocess.run([str(path / 'tests'), '--nocapture'], check=True)
