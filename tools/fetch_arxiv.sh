#!/usr/bin/env bash
# Download an arXiv paper's PDF, and its TeX source when arXiv has one, into sources/<id>/.
#   tools/fetch_arxiv.sh 1509.05363              a new-style identifier
#   tools/fetch_arxiv.sh 1509.05363v2            one particular version (the latest when no version is given)
#   tools/fetch_arxiv.sh math/0211159            an old-style identifier; its folder is sources/math-0211159/
#   tools/fetch_arxiv.sh https://arxiv.org/abs/1509.05363
# Result: sources/<id>/paper.pdf and, when there is TeX, sources/<id>/source/. Neither is committed to git.
# Some papers have no TeX on arXiv; then there is only the PDF, and the work is done from that.
set -euo pipefail

# Unpack a tar archive (gzipped or not) into a folder. A downloaded archive is not trusted: every entry must be
# a plain file or a folder with a relative path inside the archive's own folder. An absolute path, a `..`, a
# link (symbolic or hard), a device or a pipe makes the whole archive refused, and nothing is written.
# Exit code 0: unpacked. 1: not a tar archive. 3: refused.
unpack() {
  python3 - "$1" "$2" <<'PY'
import os, shutil, sys, tarfile
src, dest = sys.argv[1], sys.argv[2]
try:
    tar = tarfile.open(src, "r:*")
    members = tar.getmembers()
except (tarfile.TarError, OSError, EOFError):
    sys.exit(1)
def parts(m):
    return [p for p in m.name.replace("\\", "/").split("/") if p not in ("", ".")]
for m in members:
    if m.name.startswith(("/", "\\")) or ".." in parts(m) or (parts(m) and parts(m)[0].endswith(":")):
        sys.stderr.write("refused: the archive has an entry that points outside its own folder: %r\n" % m.name)
        sys.exit(3)
    if not (m.isreg() or m.isdir()):
        sys.stderr.write("refused: the archive has a link, a device or another special file: %r\n" % m.name)
        sys.exit(3)
for m in members:
    target = os.path.join(dest, *parts(m))
    if m.isdir():
        os.makedirs(target, exist_ok=True)
    else:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with tar.extractfile(m) as data, open(target, "wb") as out:
            shutil.copyfileobj(data, out)
PY
}
if [ "${1:-}" = "--unpack" ] && [ $# -eq 3 ]; then     # only unpack archive $2 into folder $3 (used by the tests)
  unpack "$2" "$3" && exit 0 || exit $?
fi

[ $# -eq 1 ] || { echo "usage: tools/fetch_arxiv.sh <arXiv identifier or arxiv.org link>" >&2; exit 2; }
ref=$(printf '%s' "$1" | sed -E 's#^https?://(www\.|export\.)?arxiv\.org/(abs|pdf|src|e-print)/##; s#\.pdf$##')
if ! printf '%s' "$ref" | grep -Eq '^([0-9]{4}\.[0-9]{4,5}|[a-z-]+(\.[A-Z]{2})?/[0-9]{7})(v[0-9]+)?$'; then
  echo "not an arXiv identifier: $1" >&2; exit 2
fi
id=$(printf '%s' "$ref" | sed -E 's#v[0-9]+$##')          # the folder is named without the version
dir="$(cd "$(dirname "$0")/.." && pwd)/sources/$(printf '%s' "$id" | tr '/' '-')"
mkdir -p "$dir"
curl -fsSL -A "lean-paper-template" "https://arxiv.org/pdf/$ref" -o "$dir/paper.pdf"
echo "pdf: $dir/paper.pdf"
sleep 3   # arXiv asks automated clients to go slowly
tmp=$(mktemp -d); trap 'rm -r "$tmp"' EXIT
mkdir "$tmp/source"
have_tex=no
if curl -fsSL -A "lean-paper-template" "https://arxiv.org/src/$ref" -o "$tmp/src"; then
  # What arXiv sends is a gzipped tar of the sources, or one gzipped .tex file, or (when the authors uploaded
  # no TeX) the PDF again. Unpack into a temporary folder first and move it into place only if it worked.
  unpack "$tmp/src" "$tmp/source" && unpacked=0 || unpacked=$?
  if [ "$unpacked" -eq 0 ]; then
    have_tex=yes
  elif [ "$unpacked" -eq 3 ]; then
    echo "the source archive from arXiv was refused as unsafe (see above) and was not unpacked" >&2
  elif gunzip -c "$tmp/src" > "$tmp/source/main.tex" 2>/dev/null && ! head -c 5 "$tmp/source/main.tex" | grep -q '%PDF'; then
    have_tex=yes
  elif ! head -c 5 "$tmp/src" | grep -q '%PDF' && grep -q 'documentclass\|\\begin' "$tmp/src" 2>/dev/null; then
    cp "$tmp/src" "$tmp/source/main.tex"; have_tex=yes
  fi
fi
if [ -e "$dir/source" ]; then
  echo "source: $dir/source is already there and was left as it is"
elif [ "$have_tex" = yes ] && [ -n "$(find "$tmp/source" -name '*.tex' | head -1)" ]; then
  mv "$tmp/source" "$dir/source"
  echo "source: $dir/source ($(find "$dir/source" -name '*.tex' | wc -l | tr -d ' ') .tex files)"
else
  echo "no TeX source on arXiv for $ref; work from the PDF"
fi
echo "fetched: $ref on $(date -u +%Y-%m-%d)" > "$dir/FETCHED.txt"
