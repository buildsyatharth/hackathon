import sys, importlib
part = sys.argv[1] if len(sys.argv) > 1 else '1'
outfile = sys.argv[2] if len(sys.argv) > 2 else 'out.txt'
sys.path.insert(0, 'c:/Users/DELL/OneDrive/Desktop/projects')
old = sys.stdout
sys.stdout = open(outfile, 'w', encoding='utf-8')
mod = importlib.import_module(f'scripts.verify_part{part}')
try:
    mod.main()
except SystemExit:
    pass
sys.stdout.close()
sys.stdout = old
print('done')