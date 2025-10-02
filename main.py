import subprocess, sys, os, json, re

def sanitize(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip()

def get_playlist_meta(url: str):
    p = subprocess.run(
        [sys.executable, '-m', 'yt_dlp',
         '--flat-playlist', '--print', 'playlist_title', '--print', 'n_entries', url],
        capture_output=True, text=True, check=True
    )
    lines = [l.strip() for l in p.stdout.splitlines() if l.strip()]
    title = sanitize(lines[0]) if lines else 'Playlist'
    try:
        total = int(lines[1]) if len(lines) > 1 else None
    except:
        total = None
    return title, total

def download_playlist(url: str) -> str:
    title, total = get_playlist_meta(url)
    out_dir = os.path.join(os.getcwd(), 'videos', title)
    os.makedirs(out_dir, exist_ok=True)

    archive_path = os.path.join(out_dir, 'archive.txt')

    print(f'PLAYLIST_DIR:{out_dir}', flush=True)

    cmd = [
        sys.executable, '-m', 'yt_dlp', '--newline',
        '--ignore-errors',
        '--download-archive', archive_path,
        '-f', 'bestvideo[height<=720]+bestaudio/best[height<=720]',
        '--merge-output-format', 'mp4',
        # Separa los argumentos con comas
        '--postprocessor-args', 'ffmpeg:-c:v libx264 -preset fast -crf 23 -c:a aac -b:a 192k',
        '-o', os.path.join(out_dir, '%(title)s.%(ext)s'),
        '--socket-timeout', '15',
        '--retries', '15', '--fragment-retries', '15', '--file-access-retries', '15',
        '--retry-sleep', '2',
        '-N', '4',
        url
    ]

    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding='utf-8', errors='ignore'
    )

    cur_idx = 0
    total_known = total is not None
    current_name = None

    re_item = re.compile(r'Downloading item\s+(\d+)\s+of\s+(\d+)', re.IGNORECASE)
    re_dest = re.compile(r'^\[download\]\s+Destination:\s+(.+)$', re.IGNORECASE)
    re_pct  = re.compile(r'^\[download\]\s+(\d+(?:\.\d+)?)%')

    for raw in proc.stdout:
        line = raw.strip()

        # 1) Detecta "item X de Y" para progreso global por vídeos
        m = re_item.search(line)
        if m:
            cur_idx = int(m.group(1))
            if not total_known:
                try:
                    total = int(m.group(2))
                    total_known = True
                except:
                    pass
            if total:
                pct = int(cur_idx * 100 / total)
                print(f'PROGRESS: {pct}', flush=True)
            continue

        # 2) Detecta el archivo destino -> nombre del vídeo
        m = re_dest.match(line)
        if m:
            dest = os.path.basename(m.group(1))
            current_name = os.path.splitext(dest)[0]
            print(f'DOWNLOAD: {current_name}', flush=True)
            continue

        # 3) Progreso por bytes del vídeo actual
        m = re_pct.match(line)
        if m and total:
            item_pct = float(m.group(1))
            overall = int(((max(cur_idx, 1) - 1) + item_pct / 100.0) * 100 / total)
            # Emite progreso combinado y del ítem actual
            print(f'BYTE_PROGRESS:{overall};{item_pct:.1f};{cur_idx};{total}', flush=True)
            continue

        # 4) Vídeo ya descargado (no siempre viene con "Destination")
        if 'has already been downloaded' in line:
            cur_idx += 1
            if total:
                pct = int(min(cur_idx, total) * 100 / total)
                print(f'PROGRESS: {pct}', flush=True)
            continue

    proc.wait()

    if total:
        print('PROGRESS: 100', flush=True)
    print('DONE_DOWNLOAD', flush=True)
    return out_dir

if __name__ == '__main__':
    url = sys.argv[1] if len(sys.argv) > 1 else ''
    if not url:
        print('ERROR: No URL provided.', flush=True)
        sys.exit(1)
    download_playlist(url)
