"""Расшифровка VIN. Базовый офлайн-декодер: проверка формата, производитель по WMI,
модельный год. Полную расшифровку (модель, двигатель, комплектация) подключим
отдельным провайдером через VinDecoder, когда выберем сервис."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")

# Самые частые на российском рынке. Ключ: первые 3 символа, затем первые 2.
WMI = {
    "XTA": "LADA",
    "XTT": "УАЗ",
    "X96": "ГАЗ",
    "X9F": "Ford (Россия)",
    "XW8": "Volkswagen (Россия)",
    "XWE": "Kia (Россия)",
    "Z94": "Hyundai (Россия)",
    "XWB": "Chevrolet (Россия)",
    "Z8N": "Nissan (Россия)",
    "X7L": "Renault (Россия)",
    "XUF": "Chevrolet/Opel (Россия)",
    "Z6F": "Ford (Россия)",
    "XMC": "Mitsubishi (Россия)",
    "Z7C": "Chery (Россия)",
    "LVV": "Chery",
    "LB3": "Geely",
    "LGW": "Haval",
    "LS5": "Changan",
    "LVT": "Chery Tiggo/Exeed",
    "WVW": "Volkswagen",
    "WV1": "Volkswagen",
    "WV2": "Volkswagen",
    "WAU": "Audi",
    "WBA": "BMW",
    "WBS": "BMW M",
    "WDB": "Mercedes-Benz",
    "WDD": "Mercedes-Benz",
    "W1K": "Mercedes-Benz",
    "WP0": "Porsche",
    "W0L": "Opel",
    "TMB": "Škoda",
    "VF1": "Renault",
    "VF3": "Peugeot",
    "VF7": "Citroën",
    "VSS": "SEAT",
    "YV1": "Volvo",
    "SAL": "Land Rover",
    "SAJ": "Jaguar",
    "ZFA": "Fiat",
    "JTD": "Toyota",
    "JTE": "Toyota",
    "JTM": "Toyota",
    "JT": "Toyota",
    "JN": "Nissan",
    "JM": "Mazda",
    "JHM": "Honda",
    "JF": "Subaru",
    "JMB": "Mitsubishi",
    "JS": "Suzuki",
    "KM": "Hyundai",
    "KN": "Kia",
    "KL": "Daewoo/Chevrolet",
    "1G": "General Motors",
    "1F": "Ford",
    "2T": "Toyota",
    "4T": "Toyota",
    "5YJ": "Tesla",
}

_YEAR_CODES = "ABCDEFGHJKLMNPRSTVWXY123456789"  # 1980..2009, далее цикл повторяется


class VinError(ValueError):
    pass


@dataclass
class VinInfo:
    vin: str
    manufacturer: str | None
    model_year: int | None
    model: str | None = None
    engine: str | None = None


def normalize_vin(vin: str) -> str:
    vin = vin.strip().upper().replace(" ", "")
    if not VIN_RE.match(vin):
        raise VinError("VIN — это 17 символов: латинские буквы (кроме I, O, Q) и цифры")
    return vin


def model_year(vin: str, now_year: int | None = None) -> int | None:
    code = vin[9]
    if code not in _YEAR_CODES:
        return None
    now_year = now_year or datetime.now(UTC).year
    year = 1980 + _YEAR_CODES.index(code)
    while year + 30 <= now_year + 1:
        year += 30
    return year


def manufacturer(vin: str) -> str | None:
    return WMI.get(vin[:3]) or WMI.get(vin[:2])


class VinDecoder(Protocol):
    async def decode(self, vin: str) -> VinInfo: ...


class BasicVinDecoder:
    async def decode(self, vin: str) -> VinInfo:
        vin = normalize_vin(vin)
        return VinInfo(vin=vin, manufacturer=manufacturer(vin), model_year=model_year(vin))


def get_vin_decoder() -> VinDecoder:
    return BasicVinDecoder()
