
import os
import tempfile
import subprocess
import threading
import requests

from flask import Flask, request

app = Flask(__name__)

# Tetapan daripada Environment Variables
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "")
GRAPH_VERSION = os.environ.get("GRAPH_API_VERSION", "v26.0")

BASE_URL = f"https://graph.facebook.com/{GRAPH_VERSION}"


def headers():
    return {"Authorization": f"Bearer {ACCESS_TOKEN}"}


def send_text(to, message):
    url = f"{BASE_URL}/{PHONE_NUMBER_ID}/messages"

    requests.post(
        url,
        headers=headers(),
        json={
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message}
        },
        timeout=30
    )


def get_media_url(media_id):
    response = requests.get(
        f"{BASE_URL}/{media_id}",
        headers=headers(),
        timeout=30
    )
    response.raise_for_status()
    return response.json()["url"]


def download_video(media_id, filepath):
    media_url = get_media_url(media_id)

    response = requests.get(
        media_url,
        headers=headers(),
        timeout=120
    )
    response.raise_for_status()

    with open(filepath, "wb") as file:
        file.write(response.content)


def convert_to_voice(video_path, audio_path):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i", video_path,
            "-vn",
            "-c:a", "libopus",
            "-b:a", "48k",
            "-ac", "1",
            "-ar", "48000",
            "-f", "ogg",
            audio_path
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


def upload_audio(audio_path):
    url = f"{BASE_URL}/{PHONE_NUMBER_ID}/media"

    with open(audio_path, "rb") as audio:
        response = requests.post(
            url,
            headers=headers(),
            data={"messaging_product": "whatsapp"},
            files={
                "file": ("meme.ogg", audio, "audio/ogg")
            },
            timeout=120
        )

    response.raise_for_status()
    return response.json()["id"]


def send_voice(to, audio_id):
    url = f"{BASE_URL}/{PHONE_NUMBER_ID}/messages"

    response = requests.post(
        url,
        headers=headers(),
        json={
            "messaging_product": "whatsapp",
            "to": to,
            "type": "audio",
            "audio": {
                "id": audio_id,
                "voice": True
            }
        },
        timeout=30
    )

    response.raise_for_status()


def process_video(sender, media_id):
    try:
        with tempfile.TemporaryDirectory() as folder:
            video_path = os.path.join(folder, "video.mp4")
            audio_path = os.path.join(folder, "voice.ogg")

            download_video(media_id, video_path)
            convert_to_voice(video_path, audio_path)

            audio_id = upload_audio(audio_path)
            send_voice(sender, audio_id)

    except Exception as error:
        print("Processing error:", error)
        send_text(
            sender,
            "Maaf, video tu tak dapat diproses. Cuba hantar video lain."
        )


@app.route("/webhook", methods=["GET"])
def verify_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200

    return "Verification failed", 403


@app.route("/webhook", methods=["POST"])
def receive_webhook():
    data = request.get_json(silent=True) or {}

    try:
        entries = data.get("entry", [])

        for entry in entries:
            for change in entry.get("changes", []):
                value = change.get("value", {})

                for message in value.get("messages", []):
                    sender = message.get("from")
                    message_type = message.get("type")

                    if message_type == "video":
                        media_id = message["video"]["id"]

                        send_text(
                            sender,
                            "Video diterima! Sedang tukarkan kepada audio..."
                        )

                        threading.Thread(
                            target=process_video,
                            args=(sender, media_id),
                            daemon=True
                        ).start()

                    elif message_type == "text":
                        send_text(
                            sender,
                            "Hantar video meme kepada saya. Saya akan tukarkan audio untuk anda!"
                        )

    except Exception as error:
        print("Webhook error:", error)

    return "EVENT_RECEIVED", 200


@app.route("/", methods=["GET"])
def home():
    return "Meme Audio Bot is running!", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
