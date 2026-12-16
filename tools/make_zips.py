"""Build the install ZIPs (one per add-in) in the repository root, without
caches, saved settings or logs."""

import os
import sys
import zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ADDINS = ['FTCToolkit', 'AutoPocket', 'FTCGears', 'FTCPulleys', 'FTCBelts', 'FTCSprockets',
          'FTCChains']
SKIP = {'settings.json', 'last_run.log', 'last_plate.json'}

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sync_shared  # noqa: E402
import make_toolkit  # noqa: E402


def main():
    sync_shared.sync()
    make_toolkit.main([])
    for name in ADDINS:
        path = os.path.join(ROOT, name + '.zip')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for base, dirs, files in os.walk(os.path.join(ROOT, name)):
                dirs[:] = sorted(d for d in dirs if d != '__pycache__')
                for f in sorted(files):
                    if f in SKIP or f.endswith('.pyc'):
                        continue
                    full = os.path.join(base, f)
                    z.write(full, os.path.relpath(full, ROOT))
        print(name + '.zip')


if __name__ == '__main__':
    main()
