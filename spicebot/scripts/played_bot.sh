# Shared part of run_apex_444.sh and run_apex_predator.sh: start the launcher page of a bot from the
# exact code that played a given match. Not meant to be run by itself; the two scripts source it after
# setting NAME, STRATEGY, COMMIT, REF_LABEL, PORT and RESULT.
#
# The code is checked out once, at COMMIT, in its own folder (<repo>/.worktrees/played-<NAME>), so it
# stays what it was whatever happens later on the branches. The launcher is started the way it was
# for that match: the repo's Python environment, that folder's code, no SPICEBOT_*/ARENA_* settings
# from the shell. The API key is not handled here: it is pasted in the launcher's page.

set -euo pipefail

say() { printf '%s\n' "$*"; }
die() { printf 'EROARE: %s\n' "$*" >&2; exit 1; }

for required in NAME STRATEGY COMMIT REF_LABEL PORT RESULT; do
  [ -n "${!required:-}" ] || die "played_bot.sh se pornește prin run_apex_444.sh sau run_apex_predator.sh"
done

command -v git >/dev/null 2>&1 || die "git nu este instalat"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
common="$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" \
  || die "scriptul trebuie să stea în depozitul git al proiectului"
main_root="$(dirname "$common")"
frozen="$main_root/.worktrees/played-$NAME"

# 1. The code of that match, in its own folder.
if [ ! -e "$frozen/.git" ]; then
  if ! git -C "$main_root" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
    say "Versiunea $REF_LABEL nu este încă pe acest calculator: o aduc de pe GitHub ..."
    git -C "$main_root" fetch --quiet --tags origin || die "nu am putut aduce versiunea de pe GitHub (git fetch)"
    git -C "$main_root" cat-file -e "$COMMIT^{commit}" 2>/dev/null \
      || die "commit-ul $COMMIT nu există nici pe GitHub"
  fi
  say "Pregătesc o copie a codului care a jucat ($REF_LABEL) în $frozen ..."
  git -C "$main_root" worktree add --quiet --detach "$frozen" "$COMMIT" \
    || die "nu am putut crea copia de lucru $frozen"
fi

at="$(git -C "$frozen" rev-parse HEAD 2>/dev/null)" || die "$frozen nu este o copie de lucru git"
[ "$at" = "$COMMIT" ] || die "$frozen este la commit-ul ${at:0:7}, nu la ${COMMIT:0:7} ($REF_LABEL).
Șterge copia cu:  git -C \"$main_root\" worktree remove \"$frozen\"   și pornește scriptul din nou."
changed="$(git -C "$frozen" status --porcelain --untracked-files=no)"
[ -z "$changed" ] || die "în $frozen sunt fișiere modificate față de versiunea care a jucat:
$changed
Refă-le cu:  git -C \"$frozen\" checkout -- .   și pornește scriptul din nou."

# 2. The Python environment the bot ran with (the repo's own; SPICEBOT_PYTHON names another one).
python="${SPICEBOT_PYTHON:-}"
if [ -z "$python" ]; then
  for candidate in "$main_root/spicebot/.venv/bin/python" "$frozen/spicebot/.venv/bin/python"; do
    if [ -x "$candidate" ]; then python="$candidate"; break; fi
  done
fi
[ -n "$python" ] && [ -x "$python" ] || die "nu găsesc mediul Python al proiectului ($main_root/spicebot/.venv).
Instalează-l cu:  $main_root/spicebot/scripts/setup.sh   sau dă calea prin SPICEBOT_PYTHON."

# 3. Nothing from the shell may change how the bot plays: the match ran on the shipped configuration.
dropped=""
for variable in $(env | sed -n -E 's/^((SPICEBOT|ARENA)_[A-Za-z0-9_]*)=.*/\1/p'); do
  [ "$variable" = "SPICEBOT_PYTHON" ] && continue
  unset "$variable"
  dropped="$dropped $variable"
done
[ -z "$dropped" ] || say "Ignor setările din terminal (meciul a rulat fără ele):$dropped"

say ""
say "Bot:       $STRATEGY  ($RESULT)"
say "Versiune:  $REF_LABEL, commit ${COMMIT:0:7}"
say "Cod:       $frozen/spicebot"
say "Rulări:    $frozen/spicebot/var/remote/"
say ""
say "Se deschide pagina lansatorului: lipește acolo adresa serverului și cheia, apoi „Pornește botul”."
say "Dacă portul cerut este ocupat, lansatorul ia următorul liber: adresa bună este cea scrisă mai jos."
say "Oprire: butonul „Oprește” din pagină, apoi Ctrl+C aici."
say ""

cd "$frozen/spicebot"
export PYTHONPATH="$frozen/spicebot/src"
# The arguments given to the script come first (--port 8795, --no-browser); the strategy is fixed.
exec "$python" -m arena.remote --port "$PORT" "$@" --strategy "$STRATEGY"
