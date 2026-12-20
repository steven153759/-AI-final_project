from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st
from groq import Groq

APP_TITLE = "心境｜AI 個人化情緒舒緩情境生成器"
TEXT_MODEL = "openai/gpt-oss-120b"
IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CLOUDFLARE_API_BASE = "https://api.cloudflare.com/client/v4/accounts"

EMOTIONS = ["平靜", "疲累", "焦慮", "煩躁", "低落", "孤單", "開心", "有壓力"]
GOALS = ["放鬆", "平靜", "愉悅", "提升活力", "找回專注", "被理解與陪伴"]
STYLES = ["柔和寫實", "水彩插畫", "日系動畫場景", "極簡插畫", "夢幻電影感"]

# A lightweight guardrail only. It is not a clinical risk assessment.
CRISIS_TERMS = ["想死", "自殺", "輕生", "不想活", "結束生命", "傷害自己", "自殘", "想傷害別人"]

st.set_page_config(page_title=APP_TITLE, page_icon="🌿", layout="wide")

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;600;700;800&display=swap');
      html, body, [class*="css"] { font-family: 'Noto Sans TC', sans-serif; }
      .stApp { background: linear-gradient(180deg, #f5f7f1 0%, #f8f6f0 58%, #f4f2eb 100%); }
      .main .block-container { max-width: 1180px; padding-top: 2rem; padding-bottom: 3rem; }
      .hero { padding: 1.5rem 1.7rem; border-radius: 24px; background: linear-gradient(115deg,#e5eee2 0%,#f1eadc 100%); border: 1px solid #dce5d8; }
      .hero h1 { color:#30483b; font-size:2.15rem; line-height:1.25; margin:0 0 .5rem 0; }
      .hero p { color:#40564a; font-size:1rem; margin:0; line-height:1.65; }
      .section-label { color:#304b38; font-size:.95rem; letter-spacing:.08em; font-weight:800; text-transform:uppercase; }
      .result-card { background:#fffefa; border:1px solid #e3e8df; border-radius:20px; padding:1.2rem 1.35rem; }
      .soft-note { color:#45554a; font-size:.95rem; line-height:1.65; }
      .model-chip { display:inline-block; background:#edf3ea; color:#304938; padding:.3rem .65rem; border-radius:999px; font-size:.82rem; font-weight:700; margin-right:.35rem; }
      div.stButton > button { border-radius:12px; min-height:2.7rem; font-weight:600; }
      div[data-testid="stMetric"] { background:#fffefa; border:1px solid #e3e8df; border-radius:14px; padding:.7rem; }
      [data-testid="stSidebar"] { background:#eef2eb; }

      /* Accessibility: strengthen text contrast throughout the interface. */
      .stMarkdown h2, .stMarkdown h3 {
        color:#26382d !important;
        font-weight:750 !important;
      }
      .stMarkdown p, .stMarkdown li {
        color:#35483b;
      }
      [data-testid="stWidgetLabel"] p,
      [data-testid="stWidgetLabel"] label {
        color:#26382d !important;
        font-weight:650 !important;
      }
      [data-testid="stCaptionContainer"] p {
        color:#4b5b50 !important;
      }
      [data-testid="stSidebar"] p,
      [data-testid="stSidebar"] label {
        color:#2f4035;
      }
      [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
        color:#4b5b50 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_saved_secret(name: str) -> str:
    """Read a credential from environment variables or Streamlit secrets."""
    value = os.getenv(name, "").strip()
    if value:
        return value
    try:
        return str(st.secrets.get(name, "")).strip()
    except Exception:
        return ""


def get_runtime_credentials() -> tuple[str, str, str]:
    """Resolve credentials from secrets/environment, otherwise sidebar inputs."""
    groq_saved = get_saved_secret("GROQ_API_KEY")
    cf_account_saved = get_saved_secret("CLOUDFLARE_ACCOUNT_ID")
    cf_token_saved = get_saved_secret("CLOUDFLARE_API_TOKEN")

    with st.sidebar:
        st.markdown("### ⚙️ 系統設定")
        st.markdown("**Groq 文字生成**")
        if groq_saved:
            groq_key = groq_saved
            st.success("已從環境變數／Secrets 讀取 Groq API Key")
        else:
            groq_key = st.text_input(
                "Groq API Key",
                type="password",
                key="groq_api_key_input",
                help="可在 GroqCloud Console 建立。金鑰不會寫入程式檔。",
            ).strip()

        st.divider()
        st.markdown("**Cloudflare 圖片生成**")
        cf_account = cf_account_saved or st.text_input(
            "Cloudflare Account ID",
            key="cloudflare_account_id_input",
            help="Account ID 可從 Cloudflare Workers AI 的 REST API 頁面取得。",
        ).strip()
        if cf_token_saved:
            cf_token = cf_token_saved
            st.success("已從環境變數／Secrets 讀取 Cloudflare API Token")
        else:
            cf_token = st.text_input(
                "Cloudflare API Token",
                type="password",
                key="cloudflare_api_token_input",
                help="請使用 Workers AI 專用 Token，不要使用 Global API Key。",
            ).strip()

        st.divider()
        st.markdown("**本次使用模型**")
        st.caption(f"文字模型：`{TEXT_MODEL}`")
        st.caption(f"圖片模型：`{IMAGE_MODEL}`")
        st.divider()
        st.markdown("**隱私提醒**")
        st.caption("請避免輸入姓名、電話、住址等可識別個人身分的資訊。文字與圖片會送至 Groq 和 Cloudflare 處理。")

    return groq_key, cf_account, cf_token


def strip_json_fence(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def parse_generation(raw_text: str) -> dict[str, str]:
    cleaned = strip_json_fence(raw_text)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError("Groq 回傳內容不是有效 JSON，請重新生成。") from exc

    required = ["emotion_summary", "companion_text", "image_prompt", "image_scene", "gentle_action"]
    if not isinstance(data, dict) or any(not isinstance(data.get(key), str) for key in required):
        raise ValueError("模型回傳欄位不完整，請重新生成。")
    return data


def generate_companion(
    client: Groq,
    emotion: str,
    goal: str,
    details: str,
    style: str,
    preference: str,
    feedback: str = "",
) -> dict[str, str]:
    system_prompt = """
你是一位溫和、尊重自主性的日常情緒陪伴助手。你不是心理師，不做診斷，也不宣稱文字或圖片能治療疾病。
請使用繁體中文，語氣自然、不說教、不過度正向，不否定使用者的感受，也不要把一般情緒病理化。
請根據使用者目前情緒、希望達到的目標及補充描述，產生以下五個欄位：
1. emotion_summary：一句簡短摘要，描述你理解到的感受。
2. companion_text：約 100 至 180 個中文字的陪伴文字。先接住情緒，再提供一個簡單、可自行選擇的微小行動。
3. image_prompt：可直接交給圖片生成模型的詳細英文 Prompt。描述場景主體、構圖、光線、色彩、氛圍及視覺風格；不要包含文字、標誌或浮水印，並呼應使用者的目標情緒。
4. image_scene：繁體中文簡述圖片將呈現的情境。
5. gentle_action：一項不超過 30 字、低負擔且可自行選擇的舒緩行動。
避免醫療建議、診斷、責備、命令式語氣及不切實際的承諾。
只能輸出有效 JSON，不要加 Markdown 或程式碼區塊。JSON keys 必須是 emotion_summary、companion_text、image_prompt、image_scene、gentle_action。
""".strip()

    user_input = {
        "目前情緒": emotion,
        "希望達到的狀態": goal,
        "補充感受": details or "沒有額外補充",
        "偏好的圖片風格": style,
        "偏好的場景": preference or "請依照情緒與目標自行選擇合適場景",
        "使用者回饋／調整方向": feedback or "無；請先依照原始輸入生成",
    }

    try:
        response = client.chat.completions.create(
            model=TEXT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_input, ensure_ascii=False)},
            ],
            response_format={"type": "json_object"},
            max_completion_tokens=1800,
            reasoning_effort="low",
        )
    except Exception as exc:
        raise RuntimeError(f"Groq 文字生成 API 呼叫失敗：{type(exc).__name__}: {exc}") from exc

    content = response.choices[0].message.content
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Groq 沒有回傳文字內容，請稍後重試。")
    return parse_generation(content)


def generate_image(account_id: str, api_token: str, prompt: str) -> bytes:
    """Generate a JPEG with Cloudflare Workers AI FLUX.1 schnell."""
    if not prompt.strip():
        raise ValueError("圖片 Prompt 不可為空白。")

    endpoint = f"{CLOUDFLARE_API_BASE}/{account_id}/ai/run/{IMAGE_MODEL}"
    payload = json.dumps({"prompt": prompt.strip(), "steps": 4}).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            body = response.read()
            content_type = response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        # The error body does not include the Authorization header/token.
        detail = exc.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"Cloudflare 圖片生成失敗（HTTP {exc.code}）：{detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"無法連線 Cloudflare：{exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError("Cloudflare 圖片生成逾時，請稍後再試。") from exc

    if content_type.lower().startswith("image/"):
        image_bytes = body
    else:
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("Cloudflare 回傳格式不是有效圖片或 JSON。") from exc

        if data.get("success") is False:
            raise RuntimeError(
                "Cloudflare 回報生成失敗："
                + json.dumps(data.get("errors", data), ensure_ascii=False)[:2000]
            )

        image_b64 = (data.get("result") or {}).get("image")
        if not isinstance(image_b64, str) or not image_b64:
            raise RuntimeError("Cloudflare 回傳資料中找不到 result.image。")
        try:
            image_bytes = base64.b64decode(image_b64, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise RuntimeError("Cloudflare 回傳的圖片 Base64 格式不正確。") from exc

    if not image_bytes or len(image_bytes) < 1000:
        raise RuntimeError("Cloudflare 回傳的圖片資料是空的或不完整。")
    return image_bytes


def contains_crisis_language(text: str) -> bool:
    return any(term in text for term in CRISIS_TERMS)


def set_result(data: dict[str, str]) -> None:
    st.session_state["generation"] = data
    # Do not modify a widget key after its widget has been instantiated.
    # Apply this pending value immediately before creating the text_area.
    st.session_state["pending_image_prompt"] = data["image_prompt"]
    st.session_state["generated_image"] = None
    st.session_state["generation_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


for key, default in {
    "generation": None,
    "generated_image": None,
    "feedback_records": [],
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

st.markdown(
    """
    <div class="hero">
      <div class="section-label">PERSONALIZED EMOTIONAL WELLNESS</div>
      <h1>🌿 心境｜讓 AI 陪你走向想要的情緒</h1>
      <p>說出現在的感受，選擇想抵達的狀態，讓文字與情境畫面一起陪你慢下來。</p>
    </div>
    """,
    unsafe_allow_html=True,
)

groq_key, cf_account_id, cf_api_token = get_runtime_credentials()
credentials_ready = bool(groq_key and cf_account_id and cf_api_token)

left, right = st.columns([1.0, 1.0], gap="large")
with left:
    st.markdown("### 01　告訴我你現在的狀態")
    emotion = st.selectbox("目前的情緒", EMOTIONS, index=1)
    goal = st.selectbox("希望達到的狀態", GOALS, index=0)
    details = st.text_area(
        "補充你的感受（選填）",
        placeholder="例如：今天事情很多，腦袋停不下來，想暫時離開忙碌的節奏。",
        height=125,
        max_chars=1200,
    )
with right:
    st.markdown("### 02　選擇想像中的情境")
    style = st.selectbox("圖片風格", STYLES, index=0)
    preference = st.text_input("偏好的場景（選填）", placeholder="例如：海邊、森林、山間小屋、夜晚窗邊")
    st.markdown(
        "<div class='result-card'><b>生成方式</b><p class='soft-note'>Groq 先理解你的情緒，再產生陪伴文字與圖片描述；Cloudflare FLUX.1 schnell 依照描述生成情境圖。</p><span class='model-chip'>Groq 文字生成</span><span class='model-chip'>FLUX.1 圖片生成</span></div>",
        unsafe_allow_html=True,
    )

all_user_text = " ".join([emotion, goal, details or "", preference or ""])
crisis_detected = contains_crisis_language(all_user_text)
if crisis_detected:
    st.warning("你的描述可能涉及人身安全風險。本工具不能取代真人協助；請優先聯絡可信任的人，若有立即危險，請聯絡當地緊急服務。系統暫停生成。")

if not credentials_ready:
    st.info("請先在左側填入 Groq API Key、Cloudflare Account ID 與 Cloudflare API Token，才能開始生成。")

if st.button(
    "✨ 生成我的舒緩情境",
    type="primary",
    use_container_width=True,
    disabled=(not credentials_ready or crisis_detected),
):
    try:
        groq_client = Groq(api_key=groq_key, timeout=90.0, max_retries=1)
        with st.spinner("Groq 正在理解你的情緒並撰寫陪伴文字…"):
            generated = generate_companion(groq_client, emotion, goal, details, style, preference)
        set_result(generated)
        with st.spinner("Cloudflare FLUX.1 schnell 正在生成情境圖片…"):
            st.session_state["generated_image"] = generate_image(
                cf_account_id, cf_api_token, generated["image_prompt"]
            )
        st.success("舒緩情境已生成！你可以修改圖片 Prompt 或提供回饋。")
    except Exception as exc:
        st.error(f"生成時發生問題：{exc}")

result = st.session_state.get("generation")
if result:
    st.divider()
    st.markdown("## ✨ 你的個人化舒緩情境")
    st.caption(
        f"生成時間：{st.session_state.get('generation_time', '本次工作階段')}　"
        f"|　文字：{TEXT_MODEL}（Groq）　|　圖片：{IMAGE_MODEL}（Cloudflare Workers AI）"
    )
    c_text, c_image = st.columns([0.95, 1.05], gap="large")
    with c_text:
        st.markdown("### 💬 給你的陪伴文字")
        with st.container(border=True):
            st.write(result["companion_text"])
        st.markdown("**我理解到的狀態**")
        st.write(result["emotion_summary"])
        st.markdown("**可以試試的小行動**")
        st.info(result["gentle_action"])
        st.markdown("**圖片情境概念**")
        st.write(result["image_scene"])
    with c_image:
        st.markdown("### 🖼️ 為你生成的情境圖片")
        image_bytes = st.session_state.get("generated_image")
        if image_bytes:
            st.image(image_bytes, use_container_width=True)
            st.download_button(
                "下載情境圖片",
                data=image_bytes,
                file_name="emotion_relief_scene.jpg",
                mime="image/jpeg",
            )
        else:
            st.info("目前尚未生成圖片，請檢查 Cloudflare 設定後重新生成。")

    st.markdown("### 03　調整與重新生成")
    st.caption("可以直接修改圖片 Prompt，單獨重新生成圖片，不必重新產生陪伴文字。")

    # Streamlit requires a widget's session-state value to be set before
    # the widget is instantiated during the current script run.
    if "pending_image_prompt" in st.session_state:
        st.session_state["image_prompt_editor"] = st.session_state.pop("pending_image_prompt")
    elif "image_prompt_editor" not in st.session_state:
        st.session_state["image_prompt_editor"] = result.get("image_prompt", "")

    edited_prompt = st.text_area("圖片生成 Prompt（可編輯）", key="image_prompt_editor", height=130)
    a, b = st.columns(2)
    with a:
        if st.button("🔄 依照目前 Prompt 重新生成圖片", use_container_width=True, disabled=not credentials_ready):
            try:
                with st.spinner("Cloudflare FLUX.1 schnell 正在重新生成圖片…"):
                    st.session_state["generated_image"] = generate_image(
                        cf_account_id, cf_api_token, edited_prompt
                    )
                    st.session_state["generation"]["image_prompt"] = edited_prompt
                st.success("圖片已更新。")
                st.rerun()
            except Exception as exc:
                st.error(f"圖片生成失敗：{exc}")
    with b:
        if st.button("🔄 重新生成文字與圖片", use_container_width=True, disabled=not credentials_ready):
            try:
                groq_client = Groq(api_key=groq_key, timeout=90.0, max_retries=1)
                feedback_for_regen = st.session_state.get("feedback_note", "")
                with st.spinner("Groq 正在依照你的回饋重新生成文字與圖片描述…"):
                    regenerated = generate_companion(
                        groq_client, emotion, goal, details, style, preference, feedback_for_regen
                    )
                set_result(regenerated)
                with st.spinner("Cloudflare FLUX.1 schnell 正在生成更新後的圖片…"):
                    st.session_state["generated_image"] = generate_image(
                        cf_account_id, cf_api_token, regenerated["image_prompt"]
                    )
                st.success("文字與圖片都已更新。")
                st.rerun()
            except Exception as exc:
                st.error(f"重新生成失敗：{exc}")

    st.markdown("### 04　使用者回饋")
    f1, f2 = st.columns(2)
    with f1:
        text_rating = st.select_slider("陪伴文字符合需求的程度", options=[1, 2, 3, 4, 5], value=4)
    with f2:
        image_rating = st.select_slider("情境圖片符合需求的程度", options=[1, 2, 3, 4, 5], value=4)
    feedback_note = st.text_area(
        "希望下次如何調整？",
        key="feedback_note",
        placeholder="例如：文字再簡短一點，圖片希望更有空間感、色調再偏暖。",
        height=85,
    )
    if st.button("送出本次回饋", use_container_width=True):
        st.session_state["feedback_records"].append(
            {
                "時間": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "情緒": emotion,
                "目標": goal,
                "文字評分": text_rating,
                "圖片評分": image_rating,
                "回饋": feedback_note,
            }
        )
        st.success("已記錄在目前工作階段。你可以按上方重新生成按鈕，讓 Groq 參考你的調整方向。")

    if st.session_state["feedback_records"]:
        csv_data = pd.DataFrame(st.session_state["feedback_records"]).to_csv(
            index=False
        ).encode("utf-8-sig")
        st.download_button(
            "下載本次回饋紀錄（CSV）",
            data=csv_data,
            file_name="emotion_relief_feedback.csv",
            mime="text/csv",
        )

    with st.expander("查看模型生成紀錄（作業截圖可用）"):
        st.markdown(f"**文字服務：** Groq｜`{TEXT_MODEL}`")
        st.markdown(f"**圖片服務：** Cloudflare Workers AI｜`{IMAGE_MODEL}`")
        st.markdown("**目前使用的圖片 Prompt：**")
        st.code(st.session_state.get("image_prompt_editor", result["image_prompt"]), language="text")
        st.markdown("**模型生成的陪伴文字：**")
        st.write(result["companion_text"])

st.divider()
st.caption("本工具僅供日常情緒整理與情境想像，不提供心理疾病診斷或治療。請避免輸入可識別個人身分的資訊。")
