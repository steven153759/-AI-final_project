"""Test Cloudflare Workers AI FLUX.1 schnell without saving credentials.

Run from the project virtual environment:
    python test_cloudflare_flux.py

The API token is requested with getpass and is not written to disk.
"""

from __future__ import annotations

import base64
import getpass
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

MODEL_ID = "@cf/black-forest-labs/flux-1-schnell"
API_BASE = "https://api.cloudflare.com/client/v4/accounts"
OUTPUT_FILE = Path(__file__).resolve().parent / "cloudflare_flux_test.jpg"


def main() -> int:
    print("=== Cloudflare Workers AI / FLUX.1 schnell connection test ===")
    account_id = input("Cloudflare Account ID: ").strip()
    if not account_id:
        print("Error: Account ID cannot be empty.")
        return 1

    api_token = getpass.getpass("Cloudflare API Token (input hidden): ").strip()
    if not api_token:
        print("Error: API Token cannot be empty.")
        return 1

    prompt = (
        "A peaceful seaside at sunset, gentle calm ocean waves, "
        "soft golden light, pastel blue and warm peach sky, "
        "quiet and comforting atmosphere, cinematic landscape photography, "
        "no people, no text, no watermark."
    )

    url = f"{API_BASE}/{account_id}/ai/run/{MODEL_ID}"
    payload = json.dumps({"prompt": prompt, "steps": 4}).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    # Drop the local reference as soon as the request has been created.
    del api_token

    print("\nSending one test image request. Please wait for the API response...")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            response_bytes = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(error_body)
            messages = parsed.get("errors") or parsed.get("messages") or parsed
            detail = json.dumps(messages, ensure_ascii=False)
        except json.JSONDecodeError:
            detail = error_body[:2000]
        print(f"\nHTTP error: {exc.code}")
        print(detail[:4000])
        print("\nCheck Account ID, token permissions (Workers AI Read/Edit), model availability and quota.")
        return 1
    except urllib.error.URLError as exc:
        print(f"\nConnection error: {exc.reason}")
        print("Check your internet connection and try again.")
        return 1
    except TimeoutError:
        print("\nThe request timed out. Try again later.")
        return 1

    # Some model endpoints return a direct image; Workers AI REST responses
    # commonly return JSON with result.image containing a base64-encoded JPEG.
    image_bytes: bytes | None = None
    if "json" in content_type.lower() or response_bytes[:1] in (b"{", b"["):
        try:
            data = json.loads(response_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            print("The API response was not valid JSON or image data.")
            return 1

        if data.get("success") is False:
            print("Cloudflare reported an unsuccessful request:")
            print(json.dumps(data.get("errors", data), ensure_ascii=False, indent=2)[:4000])
            return 1

        image_b64 = (data.get("result") or {}).get("image")
        if not isinstance(image_b64, str) or not image_b64:
            print("The API response did not contain result.image.")
            print(json.dumps(data, ensure_ascii=False, indent=2)[:2000])
            return 1
        try:
            image_bytes = base64.b64decode(image_b64, validate=True)
        except (ValueError, base64.binascii.Error):
            print("The returned image field was not valid Base64.")
            return 1
    elif content_type.lower().startswith("image/"):
        image_bytes = response_bytes
    else:
        print(f"Unexpected response Content-Type: {content_type}")
        print(response_bytes[:1000].decode("utf-8", errors="replace"))
        return 1

    if not image_bytes or len(image_bytes) < 1000:
        print("The API returned an empty or unexpectedly small image.")
        return 1

    try:
        OUTPUT_FILE.write_bytes(image_bytes)
    except OSError as exc:
        print(f"Could not save the generated image: {exc}")
        return 1

    print("\nSUCCESS: FLUX.1 schnell generated an image.")
    print(f"Saved image: {OUTPUT_FILE}")
    print(f"Image size: {len(image_bytes):,} bytes")
    print("Prompt used:")
    print(prompt)
    print("\nYou can open cloudflare_flux_test.jpg from the VS Code Explorer.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
