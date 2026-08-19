import os
import requests
import subprocess
import random
import time
from tqdm import tqdm

API_DOMAIN = "api.vxtwitter.com"

BASE = os.path.dirname(os.path.abspath(__file__))

VIDEO_DIR = os.path.join(BASE, "downloads", "videos")
IMAGE_DIR = os.path.join(BASE, "downloads", "images")

os.makedirs(VIDEO_DIR, exist_ok=True)
os.makedirs(IMAGE_DIR, exist_ok=True)


# =========================
# RANDOM USER AGENT
# =========================

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
    "Mozilla/5.0 (X11; Linux x86_64)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)",
    "Mozilla/5.0 (Linux; Android 13)"
]


def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Referer": "https://x.com/"
    }


# =========================
# SMART DELAY
# =========================

fail_count = 0


def smart_delay():
    global fail_count

    base = random.uniform(2, 5)
    delay = base + (fail_count * 2)

    print(f"⏳ Delay {delay:.2f} detik")
    time.sleep(delay)


# =========================
# UNIQUE FILE NAME
# =========================

def get_unique_filename(directory, filename):
    base, ext = os.path.splitext(filename)

    counter = 1
    new_name = filename
    path = os.path.join(directory, new_name)

    while os.path.exists(path):
        new_name = f"{base}_{counter}{ext}"
        path = os.path.join(directory, new_name)
        counter += 1

    return path


# =========================
# DOWNLOAD FILE
# =========================

def download_file(url, path):
    global fail_count

    for attempt in range(3):
        try:
            r = requests.get(
                url,
                headers=get_headers(),
                stream=True,
                timeout=30
            )

            if r.status_code != 200:
                raise Exception(f"Download gagal dengan status code {r.status_code}")

            size = int(r.headers.get("content-length", 0))

            with open(path, "wb") as f, tqdm(
                total=size,
                unit="B",
                unit_scale=True,
                desc=os.path.basename(path)
            ) as bar:

                for chunk in r.iter_content(1024):
                    if chunk:
                        f.write(chunk)
                        bar.update(len(chunk))

            fail_count = 0
            return

        except Exception as e:
            print(f"⚠️ Retry download... (Percobaan {attempt + 1}) - Error: {e}")
            fail_count += 1
            time.sleep(random.uniform(3, 7))


def download_m3u8(url, path):
    global fail_count
    headers = get_headers()
    ua = headers["User-Agent"]
    referer = headers["Referer"]

    for attempt in range(3):
        try:
            cmd = [
                "ffmpeg",
                "-y",  # overwrite
                "-loglevel", "error",
                "-user_agent", ua,
                "-headers", f"Referer: {referer}\r\n",
                "-i", url,
                "-c", "copy",
                path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                print(f"⚠️ FFmpeg error: {result.stderr.strip()}")
                raise Exception("FFmpeg gagal")

            fail_count = 0
            return

        except Exception as e:
            print(f"⚠️ Retry download video M3U8... (Percobaan {attempt + 1}) - Error: {e}")
            fail_count += 1
            time.sleep(random.uniform(3, 7))


# =========================
# GET DATA
# =========================

def get_data(url):
    global fail_count

    if "x.com" in url:
        api = url.replace("x.com", API_DOMAIN)
    elif "twitter.com" in url:
        api = url.replace("twitter.com", API_DOMAIN)
    else:
        api = url

    for attempt in range(3):
        try:
            r = requests.get(
                api,
                headers=get_headers(),
                timeout=15
            )

            if r.status_code == 429:
                print("🚫 Rate limited. Menunggu...")
                fail_count += 1
                time.sleep(15)
                continue

            data = r.json()
            fail_count = 0
            return data

        except Exception:
            fail_count += 1
            time.sleep(random.uniform(3, 7))

    return None


# =========================
# HANDLE DOWNLOAD
# =========================

def handle_download(data, tweet_url):
    # Membersihkan query parameters dari tweet_id
    tweet_id_raw = tweet_url.split("/")[-1]
    tweet_id = tweet_id_raw.split("?")[0]

    media_list = data.get("media_extended", [])

    if not media_list:
        print("❌ Tidak ada media")
        return

    img_count = 1

    for media in media_list:
        media_type = media.get("type")

        if media_type == "image":
            img = media["url"] + "?name=orig"
            filename = f"{tweet_id}_{img_count}.jpg"
            path = get_unique_filename(IMAGE_DIR, filename)

            print("📸 Download:", os.path.basename(path))
            download_file(img, path)

            img_count += 1
            smart_delay()

        elif media_type == "video" or media_type == "gif":
            media_url = media["url"]
            filename = f"{tweet_id}.mp4"
            path = get_unique_filename(VIDEO_DIR, filename)

            if media_url.endswith(".mp4") or ".mp4?" in media_url:
                print("🎬 Download video (MP4):", os.path.basename(path))
                download_file(media_url, path)
            else:
                print("🎬 Download video (M3U8):", os.path.basename(path))
                download_m3u8(media_url, path)

            smart_delay()


# =========================
# DOWNLOAD MODES
# =========================

def download_single():
    url = input("URL X/Twitter: ")
    data = get_data(url)
    if data:
        handle_download(data, url)


def download_multi():
    print("Masukkan URL (ketik done jika selesai)")
    while True:
        url = input("URL: ")
        if url == "done":
            break

        data = get_data(url)
        if data:
            handle_download(data, url)

        smart_delay()


def parse_range(range_str, total):
    """
    Terima input seperti:
    - "50"      -> ambil 50 pertama
    - "1-50"    -> ambil index 1 s/d 50
    - "all"     -> ambil semua
    Return (start_idx, end_idx) 0-based, end exclusive.
    """
    range_str = range_str.strip().lower()

    if range_str == "" or range_str == "all":
        return 0, total

    if "-" in range_str:
        try:
            start, end = range_str.split("-")
            start = int(start)
            end = int(end)
        except ValueError:
            print("⚠️ Format range salah, pakai semua list")
            return 0, total

        start_idx = max(0, start - 1)
        end_idx = min(total, end)
        return start_idx, end_idx

    try:
        n = int(range_str)
        return 0, min(total, n)
    except ValueError:
        print("⚠️ Format salah, pakai semua list")
        return 0, total


def download_bulk():
    file = input("Nama file txt: ")

    if not os.path.exists(file):
        print("File tidak ditemukan")
        return

    with open(file) as f:
        links = [line.strip() for line in f.read().splitlines() if line.strip()]

    total = len(links)

    if total == 0:
        print("❌ List kosong")
        return

    print(f"📋 Total list: {total}")

    range_str = input("Mau download berapa? (contoh: 50 / 1-50 / all): ")

    start_idx, end_idx = parse_range(range_str, total)

    selected = links[start_idx:end_idx]

    print(f"▶️ Akan download {len(selected)} link (index {start_idx + 1}-{end_idx})")

    success_links = []

    for link in selected:
        data = get_data(link)

        if data:
            handle_download(data, link)
            success_links.append(link)
        else:
            print(f"❌ Gagal ambil data: {link} (tetap di list)")

        smart_delay()

    # update bulk.txt: hapus link yang sudah sukses didownload
    remaining = [l for l in links if l not in success_links]

    with open(file, "w") as f:
        f.write("\n".join(remaining))
        if remaining:
            f.write("\n")

    print(f"✅ Selesai. {len(success_links)} berhasil, {len(remaining)} sisa di {file}")


# =========================
# MENU
# =========================

def menu():
    while True:
        print("""
==============================
  X / TWITTER DOWNLOADER
==============================

1. Download Single URL
2. Download Multi URL
3. Bulk Download (TXT)
4. Exit
""")
        pilih = input("Pilih menu: ")

        if pilih == "1":
            download_single()
        elif pilih == "2":
            download_multi()
        elif pilih == "3":
            download_bulk()
        elif pilih == "4":
            break


if __name__ == "__main__":
    menu()
