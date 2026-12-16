"""Copy shared/ftccad into every FTC add-in folder (each add-in loads on its
own in Fusion, so each carries its own copy). Run after editing shared/."""

import filecmp
import os
import shutil
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.path.join(ROOT, 'shared', 'ftccad')
ADDINS = ['FTCGears', 'FTCPulleys', 'FTCBelts', 'FTCSprockets', 'FTCChains']


def files():
    return sorted(f for f in os.listdir(SRC) if f.endswith('.py'))


def in_sync():
    for a in ADDINS:
        dst = os.path.join(ROOT, a, 'ftccad')
        if not os.path.isdir(dst):
            return False
        have = sorted(f for f in os.listdir(dst) if f.endswith('.py'))
        if have != files():
            return False
        for f in files():
            if not filecmp.cmp(os.path.join(SRC, f), os.path.join(dst, f), shallow=False):
                return False
    return True


def sync():
    for a in ADDINS:
        dst = os.path.join(ROOT, a, 'ftccad')
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        os.makedirs(dst)
        for f in files():
            shutil.copy2(os.path.join(SRC, f), os.path.join(dst, f))


if __name__ == '__main__':
    if '--check' in sys.argv:
        ok = in_sync()
        print('in sync' if ok else 'OUT OF SYNC: run tools/sync_shared.py')
        sys.exit(0 if ok else 1)
    sync()
    print('copied ftccad into', ', '.join(ADDINS))
