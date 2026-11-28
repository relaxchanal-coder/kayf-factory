#!/bin/bash
cd /home/claude/tpl
for e in korea chernobyl gulf; do
  python3 render.py $e all && python3 shorts.py $e all && python3 meta.py $e > /dev/null && echo "EPISODE_DONE $e"
done
