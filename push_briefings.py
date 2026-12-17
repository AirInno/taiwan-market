# -*- coding: utf-8 -*-
"""把 Cowork 寫進本機 briefings\\ 的新簡報推上 GitHub。
Cowork 環境自 2026/12 起擋 git push，所以由 Windows 排程 TaiwanMarket_PushBriefings 執行（pythonw，無視窗）。
只處理台股、川普簡報與月報；推送失敗會還原成未提交，下次再試（避免 auto_pull.bat 的 reset --hard 把檔案清掉）。
紀錄：logs\\push_briefings_YYYYMM.txt"""
import os, re, subprocess, sys, time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAT = re.compile(r'^briefings/(\d{8}-(tw|trump)|\d{6}-monthly-review)\.md$')
SETTLE_SEC = 180          # 最近 3 分鐘內還在寫的檔案先不動
MIN_BYTES = 1000          # 太小視為沒寫完
STALE_LOCK_SEC = 3600


def log(msg):
    d = os.path.join(HERE, 'logs')
    os.makedirs(d, exist_ok=True)
    line = f'[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}'
    with open(os.path.join(d, f'push_briefings_{datetime.now():%Y%m}.txt'), 'a', encoding='utf-8') as f:
        f.write(line + '\n')
    if sys.stdout:
        print(line)


def git(*args):
    p = subprocess.run(['git', '-c', 'core.quotepath=false', *args], cwd=HERE, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', timeout=180,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    out = re.sub(r'//[^@\s/]+@', '//***@', (p.stdout + p.stderr).strip())   # 遮蔽 Token
    return p.returncode, out


def clear_stale_locks():
    for rel in ('index.lock', 'HEAD.lock', 'ORIG_HEAD.lock', os.path.join('refs', 'heads', 'main.lock')):
        p = os.path.join(HERE, '.git', rel)
        if os.path.exists(p) and time.time() - os.path.getmtime(p) > STALE_LOCK_SEC:
            os.remove(p)
            log(f'[WARN] 清除殘留鎖檔 {rel}')


def pending():
    rc, out = git('status', '--porcelain', '-uall', '--', 'briefings')
    if rc:
        raise RuntimeError(out)
    files = []
    for l in out.splitlines():
        code, path = l[:2], l[2:].strip()
        if 'D' in code or not PAT.match(path):
            continue
        full = os.path.join(HERE, path)
        if time.time() - os.path.getmtime(full) < SETTLE_SEC:
            log(f'[INFO] {path} 剛寫入，下次再推')
        elif os.path.getsize(full) < MIN_BYTES:
            log(f'[WARN] {path} 只有 {os.path.getsize(full)} bytes，疑似沒寫完，不推')
        else:
            files.append(path)
    return files


def main():
    clear_stale_locks()
    files = pending()
    if not files:
        return 0
    for args in (('add', '--', *files),
                 ('commit', '-m', 'briefing: ' + '、'.join(os.path.basename(f) for f in files), '--', *files)):
        rc, out = git(*args)
        if rc:
            log(f'[ERROR] git {args[0]} 失敗：{out[-400:]}')
            git('reset', '-q', '--', *files)
            return 1
    rc, out = git('push', 'origin', 'HEAD:main')
    if rc:
        rc, out = git('pull', '--rebase', 'origin', 'main')
        if rc:
            git('rebase', '--abort')
        else:
            rc, out = git('push', 'origin', 'HEAD:main')
    if rc:
        git('reset', '-q', '--soft', 'HEAD~1')   # 只退掉剛才這筆提交，檔案保留
        git('reset', '-q', '--', *files)
        log(f'[ERROR] 推送失敗，檔案保留，下次再試：{out[-400:]}')
        return 1
    log('[OK] 已推送 ' + '、'.join(files))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        log(f'[ERROR] {type(e).__name__}: {e}')
        sys.exit(1)
