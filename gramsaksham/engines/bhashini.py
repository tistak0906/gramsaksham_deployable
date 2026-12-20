"""Bhashini (ULCA / Dhruva) adapter: ASR, translation and TTS.

!! The request/response shapes below follow the publicly shared community client for the Bhashini pipeline API
!! and the field names could not be checked against official Bhashini documentation or a live account in the
!! environment this was written in. Treat it as UNTESTED against the live service. Fix field names in one place
!! (this file) if your account's responses differ. Credentials: BHASHINI_USER_ID and BHASHINI_API_KEY (from
!! the Bhashini/ULCA portal). Without them every function returns None and the app falls back to other providers.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request

CONFIG_URL = "https://meity-auth.ulcacontrib.org/ulca/apis/v0/model/getModelsPipeline"
INFERENCE_URL = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"
PIPELINE_ID = "64392f96daac500b55c543cd"


def _http(url: str, headers: dict, payload: dict, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class BhashiniClient:
    def __init__(self, user_id: str, api_key: str, http=_http):
        self.user_id, self.api_key, self._http = user_id, api_key, http
        self._cfg = None

    # -- pipeline discovery: gives per-language serviceIds and the inference key
    def _config(self) -> dict:
        if self._cfg is None:
            resp = self._http(CONFIG_URL, {"Content-Type": "application/json", "userID": self.user_id, "ulcaApiKey": self.api_key},
                              {"pipelineTasks": [{"taskType": "asr"}, {"taskType": "translation"}, {"taskType": "tts"}],
                               "pipelineRequestConfig": {"pipelineId": PIPELINE_ID}})
            ep = resp.get("pipelineInferenceAPIEndPoint", {})
            services = {"asr": {}, "tts": {}, "translation": {}}
            for p in resp.get("pipelineResponseConfig", []):
                for c in p.get("config", []):
                    lg = c.get("language", {})
                    key = (lg.get("sourceLanguage"), lg.get("targetLanguage")) if p["taskType"] == "translation" else lg.get("sourceLanguage")
                    services.setdefault(p["taskType"], {}).setdefault(key, c["serviceId"])
            self._cfg = dict(key=ep.get("inferenceApiKey", {}).get("value"), url=ep.get("callbackUrl") or INFERENCE_URL, services=services)
        return self._cfg

    def _infer(self, task: dict, input_data: dict) -> dict:
        cfg = self._config()
        return self._http(cfg["url"], {"Content-Type": "application/json", "Authorization": cfg["key"], "Accept": "*/*"},
                          {"pipelineTasks": [task], "inputData": input_data})

    def _service(self, task: str, key):
        sid = self._config()["services"].get(task, {}).get(key)
        if not sid:
            raise ValueError(f"Bhashini has no {task} service for {key}")
        return sid

    def asr(self, audio: bytes, lang: str, fmt: str = "wav", rate: int = 16000) -> str:
        task = {"taskType": "asr", "config": {"language": {"sourceLanguage": lang}, "serviceId": self._service("asr", lang),
                                              "audioFormat": fmt, "samplingRate": rate}}
        r = self._infer(task, {"audio": [{"audioContent": base64.b64encode(audio).decode()}]})
        return r["pipelineResponse"][0]["output"][0]["source"]

    def translate(self, text: str, src: str, tgt: str) -> str:
        task = {"taskType": "translation", "config": {"language": {"sourceLanguage": src, "targetLanguage": tgt},
                                                      "serviceId": self._service("translation", (src, tgt))}}
        r = self._infer(task, {"input": [{"source": text}]})
        return r["pipelineResponse"][0]["output"][0]["target"]

    def tts(self, text: str, lang: str, gender: str = "female", rate: int = 8000) -> bytes:
        task = {"taskType": "tts", "config": {"language": {"sourceLanguage": lang}, "serviceId": self._service("tts", lang),
                                              "gender": gender, "samplingRate": rate}}
        r = self._infer(task, {"input": [{"source": text}]})
        return base64.b64decode(r["pipelineResponse"][0]["audio"][0]["audioContent"])


_client = None


def client() -> BhashiniClient | None:
    global _client
    uid, key = os.getenv("BHASHINI_USER_ID"), os.getenv("BHASHINI_API_KEY")
    if not (uid and key):
        return None
    if _client is None:
        _client = BhashiniClient(uid, key)
    return _client


def available() -> bool:
    return client() is not None


def safe(fn, *a, **kw):
    """Run a Bhashini call; any failure returns None so callers fall back gracefully."""
    c = client()
    if not c:
        return None
    try:
        return getattr(c, fn)(*a, **kw)
    except Exception:
        return None
