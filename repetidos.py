from collections import Counter

playlist_ids = []
with open('playlist_ids.txt', 'r', encoding='utf-8') as f:
    for line in f:
        id = line.strip()
        if id:
            playlist_ids.append(id)

downloaded_ids = set()
with open('videos/Reggaeton/archive.txt', 'r', encoding='utf-8') as f:
    for line in f:
        parts = line.strip().split()
        if len(parts) == 2 and parts[0] == 'youtube':
            downloaded_ids.add(parts[1])

faltantes = set(playlist_ids) - downloaded_ids
repetidos = [id for id, count in Counter(playlist_ids).items() if count > 1]

print("Videos faltantes:", faltantes)
print("Videos repetidos:", repetidos)