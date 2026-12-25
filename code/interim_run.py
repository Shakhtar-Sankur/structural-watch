"""Interim time series for one strip from the comparisons NASA has finished so far, on a copy of the inputs."""
import sys, os, json, time
sys.argv = [sys.argv[0]] + sys.argv[1:]
import sw_pipeline as P
stack = sys.argv[1]
w = P.mintpy(stack, start=0)
if w is None: sys.exit(3)
P.summarise(stack, w)
json.dump({'interim': True, 'note': 'Built from the comparisons NASA had finished; replaced by the full strip when it completes.',
           'built': time.strftime('%Y-%m-%d %H:%M UTC')}, open(f'results/{stack}/INTERIM.json', 'w'))
import shutil; shutil.rmtree(w, ignore_errors=True)
P.log('=== interim done', stack)
