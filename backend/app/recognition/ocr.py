"""Распознавание текста на фото детали. Сменный модуль: по умолчанию выключен,
подключается сервисом Yandex Vision OCR (или любым другим с тем же интерфейсом)."""

import base64
from typing import Protocol

import httpx

from app.core.config import get_settings


class OcrUnavailable(Exception):
    pass


class OcrProvider(Protocol):
    async def recognize(self, image: bytes, mime_type: str) -> str: ...


class DisabledOcr:
    async def recognize(self, image: bytes, mime_type: str) -> str:
        raise OcrUnavailable(
            "Поиск по фото пока не подключён. Введите артикул или скажите его голосом."
        )


class YandexVisionOcr:
    URL = "https://ai.api.cloud.yandex.net/ocr/v1/recognizeText"

    def __init__(self, api_key: str, folder_id: str, timeout: float = 20.0) -> None:
        self._http = httpx.AsyncClient(
            timeout=timeout,
            headers={"Authorization": f"Api-Key {api_key}", "x-folder-id": folder_id},
        )

    async def recognize(self, image: bytes, mime_type: str) -> str:
        body = {
            "content": base64.b64encode(image).decode(),
            "mimeType": mime_type,
            "languageCodes": ["ru", "en"],
            "model": "page",
        }
        try:
            r = await self._http.post(self.URL, json=body)
        except httpx.HTTPError as e:
            raise OcrUnavailable("Сервис распознавания недоступен") from e
        if r.status_code != 200:
            raise OcrUnavailable(f"Сервис распознавания вернул ошибку {r.status_code}")
        data = r.json()
        ann = (data.get("result") or data).get("textAnnotation") or {}
        return ann.get("fullText", "")


_ocr: OcrProvider | None = None


def get_ocr() -> OcrProvider:
    global _ocr
    if _ocr is None:
        s = get_settings()
        if s.ocr_provider == "yandex" and s.yandex_vision_api_key:
            _ocr = YandexVisionOcr(s.yandex_vision_api_key, s.yandex_folder_id)
        else:
            _ocr = DisabledOcr()
    return _ocr
