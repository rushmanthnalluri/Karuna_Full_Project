import base64
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, Request, UploadFile
from schemas import PainIndexRequest, PainIndexResponse, TriageRequest, TriageResponse
from services.ai_service import (
    diagnose_image_pipeline,
    get_health_status,
    pain_index as _pain_index,
    predict_diagnosis_clinical,
    predict_pain_clinical,
    predict_skin_clinical,
    predict_symptom_nlp_clinical,
    predict_triage_clinical,
    triage as _triage,
)

router = APIRouter(tags=["ai"])


@router.get("/health")
@router.get("/api/ai/health")
def health_check():
    return get_health_status()


@router.post("/api/ai/triage", response_model=TriageResponse)
async def triage_endpoint(body: TriageRequest):
    result = await _triage(
        imageDataUrl=body.imageDataUrl,
        description=body.description,
        species=body.species,
        locationLabel=body.locationLabel,
    )
    return TriageResponse(**result)


@router.post("/api/ai/pain-index", response_model=PainIndexResponse)
def pain_index_endpoint(body: PainIndexRequest):
    result = _pain_index(
        species=body.species,
        gcps1=body.gcps1,
        gcps2=body.gcps2,
        gcps3=body.gcps3,
        gcps4=body.gcps4,
        weight=body.weight,
        temperature=body.temperature,
        heartRate=body.heartRate,
    )
    return PainIndexResponse(**result)


# ── ML Diagnostic Pipeline Endpoints (Streamlit & Flutter compatible) ─────────

@router.post("/diagnose-image")
@router.post("/api/ai/analyze-photo")
async def diagnose_image_route(request: Request):
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        file = form.get("file")
        desc = str(form.get("description", "Injured animal on street"))
        if file and hasattr(file, "read"):
            contents = await file.read()
            return await diagnose_image_pipeline(contents, desc)

    # JSON fallback for Flutter base64
    body = await request.json() if request.headers.get("content-length") != "0" else {}
    img_data = body.get("imageDataUrl", "")
    desc = body.get("description", "Injured animal on street")
    if "," in img_data:
        raw_bytes = base64.b64decode(img_data.split(",", 1)[1])
    else:
        raw_bytes = b""
    return await diagnose_image_pipeline(raw_bytes, desc)


@router.post("/predict-triage")
@router.post("/api/ai/analyze")
def predict_triage_route(payload: Dict[str, Any] = Body(...)):
    return predict_triage_clinical(payload)


@router.post("/predict-pain")
def predict_pain_route(payload: Dict[str, Any] = Body(...)):
    return predict_pain_clinical(payload)


@router.post("/predict-skin")
async def predict_skin_route(file: UploadFile = File(...)):
    contents = await file.read()
    return predict_skin_clinical(contents)


@router.post("/predict-diagnosis")
def predict_diagnosis_route(payload: Dict[str, Any] = Body(...)):
    return predict_diagnosis_clinical(payload)


@router.post("/predict-symptom-nlp")
def predict_symptom_nlp_route(payload: Dict[str, Any] = Body(...)):
    return predict_symptom_nlp_clinical(payload)


@router.post("/api/ai/firstaid")
async def firstaid_endpoint(payload: Dict[str, Any] = Body(...)):
    """
    Sita AI chatbot endpoint.
    Priority: Groq (llama-3.3-70b) → Gemini 1.5 Flash → species-specific fallback.
    Both APIs are free with no credit card required.
    Get Groq key: https://console.groq.com/keys
    Get Gemini key: https://aistudio.google.com
    """
    from config import settings

    species = str(payload.get("species", "animal")).strip()
    injury_desc = str(payload.get("injuryDescription", "")).strip()
    location_ctx = str(payload.get("locationContext", "street / public place")).strip()
    language = str(payload.get("language", "English")).strip()

    system_prompt = (
        "You are Sita, a warm and calm AI animal rescue guide for Karuṇā — "
        "an Indian street animal rescue platform. "
        "You help citizens who have found injured stray animals. "
        "Always respond in clear, simple language that a non-expert can follow on the street. "
        "If the user writes in Hindi or Telugu, reply in the same language. "
        "Keep replies concise: 3-5 numbered steps maximum. "
        "Never recommend home surgery or invasive procedures. "
        "Always end by advising the person to contact a local vet or Karuṇā NGO."
    )
    user_message = (
        f"Animal: {species}\n"
        f"Situation: {injury_desc}\n"
        f"Location: {location_ctx}\n"
        f"Language preference: {language}\n\n"
        "What should the person do right now? Give numbered steps."
    )

    def _parse_lines(text: str) -> list:
        lines = [
            line.strip().lstrip("•-*123456789. ").strip()
            for line in text.splitlines()
            if line.strip() and len(line.strip()) > 10
        ]
        return lines if lines else [text.strip()]

    # ── 1. Try Groq (llama-3.3-70b-versatile — fastest, free, no CC needed) ──
    groq_key = getattr(settings, "GROQ_API_KEY", "") or ""
    if groq_key:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": "llama-3.3-70b-versatile",
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message},
                        ],
                        "temperature": 0.4,
                        "max_tokens": 512,
                    },
                )
            if resp.status_code == 200:
                text_out = resp.json()["choices"][0]["message"]["content"].strip()
                if text_out:
                    return {
                        "immediateSteps": _parse_lines(text_out),
                        "doNotDo": [
                            "Do not apply human medicines without vet advice",
                            "Do not force-feed an unconscious animal",
                        ],
                        "whenToCallVet": "Contact the nearest vet or Karuṇā NGO if bleeding is heavy or the animal cannot breathe.",
                        "estimatedWaitAdvice": "Keep the animal calm, shaded, and still until help arrives.",
                        "source": "groq",
                        "rawText": text_out,
                    }
        except Exception as e:
            print(f"⚠️ Groq call failed: {e}")

    # ── 2. Try Gemini 1.5 Flash fallback ────────────────────────────────────
    gemini_key = getattr(settings, "GEMINI_API_KEY", "") or ""
    if gemini_key:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={gemini_key}",
                    json={
                        "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_message}"}]}],
                        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 512},
                    },
                )
            if resp.status_code == 200:
                text_out = (
                    resp.json()
                    .get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                if text_out:
                    return {
                        "immediateSteps": _parse_lines(text_out),
                        "doNotDo": [
                            "Do not apply human medicines without vet advice",
                            "Do not force-feed an unconscious animal",
                        ],
                        "whenToCallVet": "Contact the nearest vet or Karuṇā NGO if bleeding is heavy or the animal cannot breathe.",
                        "estimatedWaitAdvice": "Keep the animal calm, shaded, and still until help arrives.",
                        "source": "gemini",
                        "rawText": text_out,
                    }
        except Exception as e:
            print(f"⚠️ Gemini call failed: {e}")

    # ── 3. Species-specific structured fallback (always works offline) ───────
    _FALLBACK: Dict[str, Any] = {
        "dog": {
            "steps": [
                "Approach slowly and calmly — do not run or shout near the dog.",
                "Offer clean water in a shallow container and soft food if available.",
                "Gently clean visible wounds with diluted turmeric water or saline from a safe distance.",
                "Do not pull embedded objects — stabilize them in place and call a vet.",
                "Contact your nearest Karuṇā NGO for emergency dispatch.",
            ],
            "doNot": ["Do not force-feed", "Do not drag the injured limb", "Do not apply Dettol directly on wounds"],
        },
        "cat": {
            "steps": [
                "Wrap the cat gently in a soft towel (burrito wrap) to prevent scratching.",
                "Place in a dark, quiet box with air holes to reduce panic.",
                "Do NOT use Dettol, Savlon, or Tea Tree oil — all are toxic to cats.",
                "Offer water via syringe only; do not force-feed.",
                "Transport to the nearest vet clinic immediately.",
            ],
            "doNot": ["Do not use Dettol or Tea Tree oil — fatal to cats", "Do not force-feed", "Do not leave unattended outdoors"],
        },
        "cow": {
            "steps": [
                "Keep the cow calm and seated (sternal recumbency) in a shaded area.",
                "Do NOT force the animal to stand on an injured limb — can worsen fractures.",
                "Offer fresh water and green fodder within neck reach.",
                "Apply D-Mag or Topicure spray to keep flies away from open wounds.",
                "Call a large-animal vet or NGO equipped with a hydraulic crane ambulance.",
            ],
            "doNot": ["Do not beat or force movement", "Do not apply harsh chemicals to wounds", "Do not leave without shade or water"],
        },
        "horse": {
            "steps": [
                "Keep the horse completely still — running on a fractured leg is fatal.",
                "Support the injured limb gently without applying pressure to it.",
                "Call an equine vet immediately — horse injuries are emergencies.",
                "For colic: walk slowly, do not let the horse roll.",
                "Keep the horse calm with a familiar person nearby.",
            ],
            "doNot": ["Do not allow running", "Do not try to splint the limb yourself", "Do not leave the horse unattended"],
        },
        "sheep": {
            "steps": [
                "Move the sheep gently to a dry, shaded area away from the flock.",
                "Check hooves for foot rot — common cause of lameness in sheep.",
                "Offer hay and clean water; sheep stop eating when in pain.",
                "Apply Negasunt powder to open wounds to prevent maggot infestation.",
                "Contact a livestock vet or NGO for proper treatment.",
            ],
            "doNot": ["Do not separate from flock for too long without supervision", "Do not apply strong disinfectants", "Do not ignore limping — worsens quickly"],
        },
        "bird": {
            "steps": [
                "Place the bird in a small dark cardboard box with air holes to calm it.",
                "Keep the box warm with a wrapped hot water bottle under half the box (28-32°C).",
                "Do NOT offer water forcibly — birds easily aspirate and can drown.",
                "Do NOT attempt to straighten a broken wing without vet guidance.",
                "Contact an avian vet or wildlife rescue centre immediately.",
            ],
            "doNot": ["Do not force-feed water", "Do not try to fix the wing yourself", "Do not expose to bright light or loud noise"],
        },
    }
    fb = _FALLBACK.get(species.lower(), _FALLBACK["dog"])
    return {
        "immediateSteps": fb["steps"],
        "doNotDo": fb["doNot"],
        "whenToCallVet": "Call immediately if the animal is bleeding heavily, cannot breathe normally, or is unconscious.",
        "estimatedWaitAdvice": "Keep the animal in a calm, shaded spot and limit movement until professional help arrives.",
        "source": "fallback",
    }


@router.get("/api/ai/summary/{case_id}")
def case_summary_endpoint(case_id: int):
    return {
        "caseId": case_id,
        "clinicalSummary": "Animal shows localized traumatic tissue inflammation requiring broad-spectrum antibacterial coverage and NSAID pain management.",
        "recommendedAction": "Transport to clinic for thorough wound debridement and sterile dressing.",
    }
