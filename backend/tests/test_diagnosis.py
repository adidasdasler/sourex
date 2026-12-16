import pytest

from app.diagnosis.knowledge import match_symptoms


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Стучит спереди справа на кочках", "knock_front_bumps"),
        ("скрипят тормоза, свист при торможении", "brake_squeal"),
        ("машина троит и дёргается", "misfire"),
        ("плохо заводится по утрам", "hard_start"),
        ("закипел на пробке", "overheat"),
    ],
)
def test_match(text, expected):
    assert expected in [s.id for s in match_symptoms(text)]


async def test_diagnosis_endpoint(client):
    r = (
        await client.post("/api/diagnosis", json={"text": "Стук спереди на кочках, ошибка P0300"})
    ).json()
    assert r["found"][0]["id"] == "knock_front_bumps"
    assert r["found"][0]["causes"][0]["parts"] == ["Стойка стабилизатора"]
    assert r["obd"][0]["code"] == "P0300" and "Свечи зажигания" in r["obd"][0]["parts"]
    assert "Подберите" in r["selection_text"]
    quick = (await client.get("/api/diagnosis/symptoms")).json()
    r = (await client.post("/api/diagnosis", json={"text": quick[0]["id"]})).json()
    assert r["found"][0]["title"] == quick[0]["title"]
    assert (await client.post("/api/diagnosis", json={"text": "всё отлично"})).json()["found"] == []


async def test_obd(client):
    r = await client.get("/api/obd/p0420")
    assert r.json()["title"] == "Катализатор"
    assert (await client.get("/api/obd/P9999")).status_code == 404
    assert (await client.get("/api/obd/hello")).status_code == 422
