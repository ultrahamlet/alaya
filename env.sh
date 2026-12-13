export PATH="$PWD/.node/node_modules/.bin:$HOME/.local/bin:$PATH:/usr/local/cuda/bin"
if ! command -v node >/dev/null; then
 for n in "$HOME"/.nvm/versions/node/v*/bin; do
   if [ -x "$n/node" ]; then export PATH="$n:$PATH"; fi
 done
fi
