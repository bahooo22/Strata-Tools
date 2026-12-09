import os, sys, pathlib
sys.stdout.reconfigure(encoding='utf-8')

T = pathlib.Path('C:/Projects/Strata-3060Ti/tmp')
targets = sorted(p for p in T.iterdir() if p.name.startswith('log2md'))
tot_n = tot_b = 0
reparse = []
errors = []
for top in targets:
    n = b = 0
    if top.is_file() and not top.is_dir():
        st = os.lstat(top)
        if getattr(st, 'st_file_attributes', 0) & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
            reparse.append(str(top))
        n, b = 1, st.st_size
    else:
        for root, dirs, files in os.walk(top, followlinks=False):
            rp = pathlib.Path(root)
            for name in dirs:
                p = rp / name
                try:
                    st = os.lstat(p)
                    if getattr(st, 'st_file_attributes', 0) & 0x400:
                        reparse.append(str(p) + ' (ссылка; обход symlink-каталогов и так выключен)')
                except OSError as e:
                    errors.append(f'{p}: {e}')
            for name in files:
                p = rp / name
                try:
                    st = os.lstat(p)
                    if getattr(st, 'st_file_attributes', 0) & 0x400:
                        reparse.append(str(p))
                    n += 1
                    b += st.st_size
                except OSError as e:
                    errors.append(f'{p}: {e}')
    print(top.name.ljust(22), n, 'узлов /', b, 'Б')
    tot_n += n
    tot_b += b
print('ИТОГО:', tot_n, 'узлов /', tot_b, 'Б =', round(tot_b / 1024 / 1024, 1), 'МиБ =', round(tot_b / 1024**3, 2), 'ГиБ')
print('reparse-точек:', len(reparse))
for x in reparse[:10]:
    print('  ', x)
print('ошибок обхода:', len(errors))
for x in errors[:5]:
    print('  ', x)
