from pywb.utils.canonicalize import canonicalize
from pywb.warcserver.index.cdxobject import CDXObject, URLKEY, ORIGINAL
from pywb.indexer.cdxindexer import CDXJ

import heapq
import itertools
import os
import shutil
import tempfile


# Number of index lines to sort in memory at a time (about 200 MB)
SORT_CHUNK_LINES = 500000


#=============================================================================
def sort_index(filename):
    """
    Sort the lines of an index file. Sorts chunks of the file in memory and
    then merges them, as the full index may not fit in memory.
    """
    chunks = []

    try:
        with open(filename, 'rb') as fh:
            while True:
                lines = sorted(itertools.islice(fh, SORT_CHUNK_LINES))
                if not lines:
                    break

                chunk = tempfile.TemporaryFile(dir=os.path.dirname(filename))
                chunks.append(chunk)
                chunk.writelines(lines)
                del lines
                chunk.seek(0)

        with open(filename, 'wb') as fh:
            fh.writelines(heapq.merge(*chunks))
    finally:
        for chunk in chunks:
            chunk.close()


#=============================================================================
class MigrateCDX(object):
    def __init__(self, dir_):
        self.cdx_dir = dir_

    def iter_cdx_files(self):
        for root, dirs, files in os.walk(self.cdx_dir):
            for filename in files:
                if filename.endswith('.cdx'):
                    full_path = os.path.join(root, filename)
                    yield full_path

    def count_cdx(self):
        count = 0
        for x in self.iter_cdx_files():
            count += 1
        return count

    def convert_to_cdxj(self):
        cdxj_writer = CDXJ()
        for filename in self.iter_cdx_files():
            outfile = filename + 'j'

            print('Converting {0} -> {1}'.format(filename, outfile))

            with open(outfile + '.tmp', 'w+') as out:
                with open(filename, 'rb') as fh:
                    for line in fh:
                        if line.startswith(b' CDX'):
                            continue
                        cdx = CDXObject(line)
                        cdx[URLKEY] = canonicalize(cdx[ORIGINAL])
                        cdxj_writer.write_cdx_line(out, cdx, cdx['filename'])

            # the new urlkeys may sort differently than the original ones
            sort_index(outfile + '.tmp')

            shutil.move(outfile + '.tmp', outfile)
            os.remove(filename)


