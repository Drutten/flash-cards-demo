from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from models import FlashCard, FlashCardSet

APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data"
FLASH_CARDS_PATH = DATA_DIR / "flash_cards.json"
FLASH_CARD_SETS_PATH = DATA_DIR / "flash_card_sets.json"


def ensure_data_files() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not FLASH_CARDS_PATH.exists():
        FLASH_CARDS_PATH.write_text("[]\n", encoding="utf-8")
    if not FLASH_CARD_SETS_PATH.exists():
        FLASH_CARD_SETS_PATH.write_text("[]\n", encoding="utf-8")


def load_json_list(path: Path) -> list[dict[str, Any]]:
    ensure_data_files()
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError(f"Expected a list in {path.name}")
    return data


def save_json_list(path: Path, items: list[dict[str, Any]]) -> None:
    ensure_data_files()
    with path.open("w", encoding="utf-8") as handle:
        json.dump(items, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def load_cards() -> list[FlashCard]:
    return [FlashCard.model_validate(item) for item in load_json_list(FLASH_CARDS_PATH)]


def save_cards(cards: list[FlashCard]) -> None:
    save_json_list(FLASH_CARDS_PATH, [card.model_dump() for card in cards])


def load_card_sets() -> list[FlashCardSet]:
    return [FlashCardSet.model_validate(item) for item in load_json_list(FLASH_CARD_SETS_PATH)]


def save_card_sets(card_sets: list[FlashCardSet]) -> None:
    save_json_list(FLASH_CARD_SETS_PATH, [card_set.model_dump() for card_set in card_sets])
