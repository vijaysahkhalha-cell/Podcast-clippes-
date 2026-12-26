import os
import json
import subprocess
import sys
from youtube_transcript_api import YouTubeTranscriptApi
from google import genai

YOUTUBE_URL = sys.argv[1]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

def extract_video_id(url):
    if "v=" in url:
        return url.split("v=")[1].split("&")[0]
    if "youtu.be/" in url:
        return url.split("youtu.be/")[1].split("?")[0]
    return url

def get_transcript_text(video_id):
    # Fetches YouTube captions instantly (much faster than Whisper for 4-hr pods)
    transcript = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "hi", "en-IN"])
    lines = []
    for entry in transcript:
        start = int(entry["start"])
        text = entry["text"].replace("\n", " ")
        lines.append(f"[{start}s] {text}")
    return "\n".join(lines)

def find_best_30s_clip(transcript_text):
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
You are a viral YouTube Shorts editor. Below is a timestamped transcript of a long podcast.
Find the SINGLE BEST 30-second moment (between 25 and 35 seconds long) that has:
- An immediate curiosity or controversy hook in the first 3 seconds
- A complete, punchy thought or story (no mid-sentence cutoffs)
- High retention and shareability

Return ONLY valid JSON in this exact format:
{{"start": 1245, "end": 1275, "title": "Short catchy title", "reason": "Why it will go viral"}}

Transcript:
{transcript_text[:90000]}
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    raw = response.text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(raw)

def download_and_cut(url, start_sec, end_sec, out_file="best_short.mp4"):
    duration = end_sec - start_sec
    # Download ONLY the 30-second section (saves huge time & bandwidth)
    raw_file = "raw_clip.mp4"
    cmd_dl = [
        "yt-dlp",
        "--download-sections", f"*{start_sec}-{end_sec}",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
        "--force-keyframes-at-cuts",
        "-o", raw_file,
        url
    ]
    subprocess.run(cmd_dl, check=True)

    # Center-crop to 9:16 vertical (1080x1920)
    cmd_crop = [
        "ffmpeg", "-y", "-i", raw_file,
        "-vf", "crop=ih*9/16:ih,scale=1080:1920",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        out_file
    ]
    subprocess.run(cmd_crop, check=True)

if __name__ == "__main__":
    vid_id = extract_video_id(YOUTUBE_URL)
    print(f"Fetching transcript for {vid_id}...")
    transcript = get_transcript_text(vid_id)
    
    print("Finding best 30-second viral clip...")
    best = find_best_30s_clip(transcript)
    print("Selected clip:", json.dumps(best, indent=2))
    
    download_and_cut(YOUTUBE_URL, best["start"], best["end"])
    with open("clip_info.json", "w") as f:
        json.dump(best, f, indent=2)
    print("Done! Saved best_short.mp4")
