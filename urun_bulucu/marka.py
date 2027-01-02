"""Tanınmış marka ve karakter adları: ürün adında geçiyorsa hak sahibi şikâyeti riski vardır.

Ad üzerinden kaba bir taramadır; yanlış alarm olabilir. Ürünü elemeyip sıralamada geri düşürür
(config.MARKA_CEZA_PUAN) ve kartta uyarı olarak gösterilir; karar kullanıcınındır. Panel aynı listeyi
kullanır (panel/uygulama.js, MARKALAR; tests/test_hat.py ikisinin aynı olduğunu denetler).
"""
from __future__ import annotations

import re
import unicodedata

MARKALAR = [
    "grinch", "gta", "grand theft auto", "pokemon", "pikachu", "charizard", "eevee", "gengar", "snorlax", "bulbasaur",
    "mario", "luigi", "yoshi", "kirby", "zelda", "nintendo", "playstation", "ps5", "ps4", "xbox", "disney", "mickey",
    "minnie", "stitch", "frozen", "toy story", "pixar", "marvel", "avengers", "iron man", "spider-man", "spiderman",
    "deadpool", "groot", "batman", "superman", "joker", "star wars", "darth vader", "stormtrooper", "baby yoda",
    "grogu", "mandalorian", "lightsaber", "harry potter", "hogwarts", "minecraft", "creeper", "fortnite", "roblox",
    "among us", "sonic", "pac-man", "pacman", "tetris", "hello kitty", "sanrio", "kuromi", "labubu", "snoopy",
    "peanuts", "garfield", "simpsons", "rick and morty", "shrek", "minion", "minions", "barbie", "hot wheels", "lego",
    "transformers", "godzilla", "jurassic", "naruto", "one piece", "dragon ball", "goku", "totoro", "ghibli", "bluey",
    "peppa", "paw patrol", "squid game", "stranger things", "wednesday", "witcher", "lord of the rings", "gandalf",
    "alan becker", "ferrari", "porsche", "bmw", "mercedes", "lamborghini", "nike", "adidas", "f1",
]


def _sade(metin: str | None) -> str:
    kucuk = unicodedata.normalize("NFD", str(metin or "").lower())
    return "".join(c for c in kucuk if not unicodedata.combining(c))


def bul(ad: str | None) -> list[str]:
    """Adda geçen marka/karakter adları (tam kelime olarak)."""
    a = " " + re.sub(r"[^a-z0-9-]+", " ", _sade(ad)) + " "
    return [m for m in MARKALAR if f" {m} " in a]
