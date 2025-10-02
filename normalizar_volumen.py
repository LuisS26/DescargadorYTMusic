import os, sys, subprocess, json, unicodedata

THRESHOLD_DB = -18.0

def obtener_mean_volume(path: str):
    cmd = [
        'ffmpeg', '-hide_banner',
        '-i', path, '-vn',
        '-af', 'volumedetect',
        '-threads', '2', '-f', 'null', '-'
    ]
    res = subprocess.run(
        cmd,
        stderr=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        text=True, encoding='utf-8', errors='ignore'
    )
    for line in res.stderr.splitlines():
        if 'mean_volume' in line:
            try:
                return float(line.split(':')[-1].strip().replace(' dB',''))
            except:
                return None
    return None

def normalizar_loudnorm(path: str):
    temp = path + '.norm.mp4'
    args = 'loudnorm=I=-16:TP=-1.5:LRA=11'
    cmd = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error',
        '-i', path,
        '-c:v', 'copy',        # conserva la pista de vídeo
        '-af', args,           # normalización EBU R128
        '-c:a', 'aac', '-b:a', '256k',
        '-threads', '2', '-y', temp
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(temp):
        os.replace(temp, path)
        return True
    return False

def safe_print(text):
    try:
        print(text.encode('ascii', 'replace').decode('ascii'), flush=True)
    except Exception:
        print('ERROR PRINTING LINE', flush=True)

def ascii_only(s):
    # Convierte a ASCII, reemplazando caracteres no soportados
    return unicodedata.normalize('NFKD', s).encode('ascii', 'replace').decode('ascii')

def main(target_dir: str = None):
    carpeta = target_dir or os.path.join(os.getcwd(), 'videos')
    processed = []  # lista de dicts: {'file', 'orig', 'norm'}
    for root, _, files in os.walk(carpeta):
        for f in files:
            if not f.lower().endswith('.mp4'):
                continue
            safe_name = ascii_only(f)
            full = os.path.join(root, f)
            vol  = obtener_mean_volume(full)
            if vol is None:
                safe_print(f'SKIP: {safe_name} (vol unknown)')
                processed.append({'file': safe_name, 'orig': None, 'norm': None})
            elif vol < THRESHOLD_DB:
                safe_print(f'LOW_VOL: {safe_name} ({vol} dB)')
                did = normalizar_loudnorm(full)
                new_vol = obtener_mean_volume(full) if did else None
                status = 'NORMALIZED' if did else 'SKIP_TEMP'
                safe_print(f'{status}: {safe_name} (-> {new_vol} dB)' if did else f'{status}: {safe_name}')
                processed.append({'file': safe_name, 'orig': vol, 'norm': new_vol})
            else:
                safe_print(f'NORMAL: {safe_name} ({vol} dB)')
                processed.append({'file': safe_name, 'orig': vol, 'norm': None})

    # Emite resumen estructurado en JSON (solo ASCII)
    print('SUMMARY_JSON:' + json.dumps(processed, ensure_ascii=True), flush=True)
    print('DONE_NORMALIZE', flush=True)

if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    main(arg)
